"""情感分析：词典匹配 + 否定翻转 + 程度副词加权。

打分流程（答辩口述版）：
1. 分词后扫描情感词，正面 +1、负面 -1，乘以程度副词权重；
2. 情感词前 3 个字内出现否定词，符号翻转；
3. 累加后除以 sqrt(词数) 做长度归一，再 tanh 压到 [-1, 1]；
4. 阈值 ±0.15 分三档，避免中性样本被误判。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from processing.text import normalize, tokenize

POSITIVE = {
    "好": 1.0, "很好": 1.2, "不错": 1.0, "棒": 1.2, "赞": 1.1, "满意": 1.0,
    "喜欢": 1.1, "推荐": 1.0, "值得": 1.0, "漂亮": 1.0, "美": 0.9, "干净": 1.0,
    "方便": 0.9, "舒服": 1.0, "热情": 1.0, "周到": 1.0, "实惠": 0.9, "便宜": 0.7,
    "好吃": 1.1, "新鲜": 0.9, "壮观": 1.1, "震撼": 1.2, "惊艳": 1.2, "惊喜": 1.1,
    "开心": 1.0, "愉快": 1.0, "放松": 0.9, "宁静": 0.8, "清新": 0.9, "精致": 1.0,
    "完善": 0.8, "便捷": 0.9, "划算": 0.9, "有趣": 0.9, "丰富": 0.8, "独特": 0.9,
    "难忘": 1.0, "绝美": 1.2, "值得一去": 1.2, "必去": 1.1, "打卡": 0.6,
    "满意而归": 1.2, "五星": 1.0, "好评": 1.0, "超值": 1.1, "舒服": 1.0,
    "专业": 1.0, "高": 0.6, "强烈推荐": 1.3, "性价比": 1.0, "出片": 1.0,
    "投入": 0.7, "用心": 1.0, "细致": 1.0, "贴心": 1.1, "友好": 1.0,
    "宽敞": 0.9, "整洁": 1.0, "有序": 0.8, "热闹": 0.6, "地道": 1.0,
    "鲜美": 1.1, "爽滑": 0.9, "入味": 1.0, "良心": 1.0, "靠谱": 1.0,
    "舒适": 1.0, "惬意": 1.0, "治愈": 1.1, "值得推荐": 1.2, "好去处": 1.1,
}

NEGATIVE = {
    "差": -1.0, "很差": -1.2, "糟糕": -1.2, "失望": -1.1, "坑": -1.1, "坑人": -1.3,
    "贵": -0.7, "太贵": -1.0, "脏": -1.1, "乱": -0.9, "吵": -0.9, "挤": -0.7,
    "难吃": -1.2, "不新鲜": -1.1, "排队": -0.7, "等了": -0.6, "态度差": -1.2,
    "冷漠": -1.0, "敷衍": -1.0, "破旧": -1.0, "陈旧": -0.8, "收费": -0.5,
    "宰客": -1.3, "骗": -1.2, "虚假": -1.1, "名不副实": -1.2, "后悔": -1.1,
    "无聊": -0.9, "没意思": -0.9, "一般": -0.4, "不值": -1.0, "吐槽": -0.8,
    "投诉": -1.1, "恶劣": -1.2, "恶心": -1.3, "遗憾": -0.7, "可惜": -0.6,
    "不舒服": -0.9, "不方便": -0.9, "不干净": -1.1, "不好": -1.0, "不满意": -1.1,
    "异味": -1.0, "难闻": -1.1, "拥挤": -0.8, "嘈杂": -0.9, "混乱": -1.0,
    "不清晰": -0.9, "不清楚": -0.8, "粗糙": -0.8, "冷漠无情": -1.3,
    "物非所值": -1.1, "不划算": -1.0, "差评": -1.1, "避雷": -1.2, "劝退": -1.1,
}

DEGREE = {
    "很": 1.5, "非常": 1.7, "特别": 1.6, "十分": 1.6, "太": 1.6, "极": 1.8,
    "超级": 1.7, "超": 1.5, "最": 1.7, "更": 1.2, "比较": 1.15, "稍微": 0.7,
    "有点": 0.75, "略": 0.7, "真": 1.4, "实在": 1.4, "相当": 1.5, "格外": 1.6,
}

NEGATION = {
    "不", "没", "无", "未", "别", "莫", "非", "毫无", "并不", "不是", "没有",
    # 三字否定短语会被 jieba 合成一个 token，必须单独列出，否则漏判
    "不怎么", "不太", "不够", "不很", "不十分", "算不上", "谈不上", "称不上",
}

POS_THRESHOLD = 0.15
NEG_THRESHOLD = -0.15


@dataclass
class SentimentResult:
    score: float
    label: str
    positive_hits: int
    negative_hits: int
    negated: int


def analyze(text: str) -> SentimentResult:
    body = normalize(text)
    # min_len=1：保留「好」「差」这类单字情感词，否定翻转才有意义
    tokens = tokenize(body, drop_stopwords=False, min_len=1)
    if not tokens:
        return SentimentResult(0.0, "neutral", 0, 0, 0)

    total = 0.0
    pos_hits = 0
    neg_hits = 0
    negated = 0

    for index, token in enumerate(tokens):
        # 先看整词，再看「程度副词+情感词」「否定词+情感词」这类被 jieba
        # 合成的 token（例如「太差」「不差」）。不处理这一步会漏掉大量短评。
        polarity, weight, flipped = _resolve(token)
        if polarity is None:
            continue

        if index > 0:
            prev = tokens[index - 1]
            if prev in DEGREE:
                weight *= DEGREE[prev]

        # 否定词窗口：前 3 个 token 内出现否定词则翻转
        window = tokens[max(0, index - 3) : index]
        if flipped or any(word in NEGATION for word in window):
            polarity = -polarity
            negated += 1

        total += polarity * weight
        if polarity > 0:
            pos_hits += 1
        else:
            neg_hits += 1

    # 感叹号 / 问号轻微加权，纯表情不加分（避免刷好评）
    if body.count("！") + body.count("!") >= 2:
        total *= 1.1

    normalized = total / math.sqrt(max(len(tokens), 1))
    score = math.tanh(normalized)

    if score > POS_THRESHOLD:
        label = "positive"
    elif score < NEG_THRESHOLD:
        label = "negative"
    else:
        label = "neutral"
    return SentimentResult(score, label, pos_hits, neg_hits, negated)


def _resolve(token: str) -> tuple[float | None, float, bool]:
    """把一个 token 解析成 (极性, 程度权重, 是否已翻转)。

    三级回退：
    1. 整词直接命中情感词典；
    2. 剥掉前缀程度副词后命中，权重乘以该副词；
    3. 剥掉前缀否定词后命中，标记翻转。
    第 4 级处理「太棒了」「真好啊」这类尾部带语气助词的情况。
    """
    direct = POSITIVE.get(token) or NEGATIVE.get(token)
    if direct is not None:
        return direct, 1.0, False

    for word in sorted(DEGREE, key=len, reverse=True):
        if token.startswith(word) and len(token) > len(word):
            rest = token[len(word) :]
            inner = POSITIVE.get(rest) or NEGATIVE.get(rest)
            if inner is not None:
                return inner, DEGREE[word], False

    for word in sorted(NEGATION, key=len, reverse=True):
        if token.startswith(word) and len(token) > len(word):
            rest = token[len(word) :]
            inner = POSITIVE.get(rest) or NEGATIVE.get(rest)
            if inner is not None:
                return inner, 1.0, True

    stripped = token.rstrip("了呀啊哦嘛吧呢啦")
    if stripped and stripped != token:
        return _resolve(stripped)

    return None, 1.0, False


def score_text(text: str) -> float:
    return analyze(text).score


def label_text(text: str) -> str:
    return analyze(text).label
