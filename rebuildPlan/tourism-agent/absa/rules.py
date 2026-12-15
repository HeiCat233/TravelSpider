# -*- coding: utf-8 -*-
"""规则层：分句、方面关键词、极性判断。

LLM 路径下极性由模型直接给出，本模块承担三件事：
  1. 离线降级（没有 API key 时让整条链路仍能跑通）
  2. 实验一的规则基线（关键词 vs LLM 对比）
  3. 兜底校验（LLM 漏判 overall 时按方面结果反推）

改词表或分句字符必须升 `contracts.enums.RULE_VERSION`。
"""

from collections import Counter

from contracts.enums import SENT_CN, RULE_VERSION  # noqa: F401  （版本对外可读）

# ---------------------------------------------------------------- 方面关键词
ASPECT_KEYWORDS = {
    "景色": ["风景", "景色", "景观", "湖", "山", "花", "海鸥", "拍照", "视野", "观景", "建筑", "夜景"],
    "环境": ["环境", "氛围", "安静", "吵", "噪音", "绿化", "拥挤", "人太多", "清净", "装修", "陈旧"],
    "价格": ["价格", "价钱", "性价比", "门票", "房费", "收费", "贵", "便宜", "划算", "不值", "加价", "费用", "消费"],
    "交通": ["交通", "位置", "地铁", "公交", "打车", "停车", "偏远", "难找", "出行", "距离", "导航"],
    "服务": ["服务", "态度", "前台", "服务员", "接待", "热情", "冷漠", "办理", "入住", "退房", "客服", "讲解"],
    "卫生": ["卫生", "干净", "脏", "异味", "臭味", "清洁", "打扫", "床单", "毛巾", "被套", "灰尘", "虫子"],
    "排队": ["排队", "等了", "等候", "人流", "预约", "排到", "队伍", "入园", "索道排队"],
    "设施": ["房间", "设施", "空调", "热水", "电视", "网络", "wifi", "WiFi", "隔音", "床", "卫生间",
             "洗手间", "电梯", "泳池", "健身房", "水压", "插座"],
    "餐饮": ["早餐", "餐饮", "餐厅", "吃饭", "菜品", "食物", "自助餐", "味道", "送餐", "米饭", "米线"],
}

POS_WORDS = ["不错", "满意", "干净", "方便", "热情", "舒适", "值得", "推荐", "很棒", "赞",
             "漂亮", "宽敞", "划算", "实惠", "安静", "贴心", "优秀", "喜欢", "丰富",
             "顺利", "周到", "齐全", "很好", "挺好的", "物有所值", "惊喜", "舒服", "整洁"]
NEG_WORDS = ["差", "失望", "脏", "吵", "贵", "难找", "不满", "糟糕", "简陋", "陈旧",
             "破", "坑", "不值", "拥挤", "排队", "难受", "异味", "麻烦", "冷漠", "敷衍",
             "太小", "太差", "不行", "老旧", "潮湿", "隔音不好", "慢", "等很久",
             "没有", "无法", "不能", "不够", "缺少", "坏了", "低", "小", "狭窄",
             "臭", "乱", "后悔", "极低", "一般般", "不值这个价", "差劲", "徒有其表"]

SPLIT_CHARS = "。！？；!?;\n，,"


def split_sentences(text: str) -> list[str]:
    out, buf = [], ""
    for ch in text:
        if ch in SPLIT_CHARS:
            if buf.strip():
                out.append(buf.strip())
            buf = ""
        else:
            buf += ch
    if buf.strip():
        out.append(buf.strip())
    return out


def polarity_of(sentence: str, fallback: str = "neutral") -> str:
    """正负词计分，带简单否定处理；没有信号时回退。"""
    pos = neg = 0
    for w in POS_WORDS:
        idx = sentence.find(w)
        while idx != -1:
            negated = idx > 0 and sentence[idx - 1] in "不没无别未"
            neg += 1 if negated else 0
            pos += 0 if negated else 1
            idx = sentence.find(w, idx + len(w))
    for w in NEG_WORDS:
        if w in sentence:
            neg += 1
    if pos > neg:
        return "positive"
    if neg > pos:
        return "negative"
    return fallback


def aspects_in(sentence: str) -> list[str]:
    """一个分句命中的所有方面（可能多个）。"""
    hits = []
    for aspect, kws in ASPECT_KEYWORDS.items():
        if any(k in sentence for k in kws):
            hits.append(aspect)
    return hits


def overall_of(aspects: list[dict]) -> str:
    """按方面极性反推整体情感：negative 多于 positive 记负面，反之正面。"""
    c = Counter(a.get("sentiment") for a in aspects)
    if not aspects:
        return "neutral"
    if c["negative"] > c["positive"]:
        return "negative"
    if c["positive"] > c["negative"]:
        return "positive"
    return "neutral"


def to_cn(sent: str) -> str:
    return SENT_CN.get(sent, sent)