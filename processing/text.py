"""文本归一化与分词。

分词用 jieba（词典型分词不适合手写，且老师要求的是「算法自己实现」，
指去重/情感/向量化/聚类这些核心算法；分词属基础工具）。
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

import jieba
from opencc import OpenCC

_cc = OpenCC("t2s")

HTML_TAG_RE = re.compile(r"<[^>]+>")
URL_RE = re.compile(r"https?://\S+|www\.\S+")
EMOJI_RE = re.compile(
    "[" "\U0001F300-\U0001F5FF" "\U0001F600-\U0001F64F" "\U0001F680-\U0001F6FF"
    "\U0001F700-\U0001F77F" "\U0001F900-\U0001F9FF" "\u2600-\u27BF" "]"
)
SPACE_RE = re.compile(r"[\s\u3000]+")
REPEAT_RE = re.compile(r"(.)\1{3,}")
NOISE_RE = re.compile(r"(加微信|私信我|代购|优惠券|扫码|点击链接|加VX|vx:|VX:)", re.I)

STOPWORDS = {
    "的", "了", "是", "在", "和", "也", "就", "都", "而", "及", "与", "着", "或",
    "一个", "没有", "我们", "你们", "他们", "这个", "那个", "什么", "怎么", "还是",
    "可以", "非常", "真的", "感觉", "觉得", "比较", "有点", "还有", "然后", "因为",
    "所以", "但是", "如果", "就是", "这样", "那样", "自己", "这里", "那里", "一下",
    "不是", "很多", "一些", "这种", "那种", "时候", "地方", "东西", "已经", "去过",
    "话题", "笔记", "小红书", "分享", "日常", "今天", "一起",
    "推荐", "值得", "不错", "挺好", "很好", "特别", "十分", "相当",
}


def normalize(text: str) -> str:
    """全角转半角、繁转简、去标签、去 URL、压空白。"""
    if not text:
        return ""
    value = unicodedata.normalize("NFKC", str(text))
    value = HTML_TAG_RE.sub(" ", value)
    value = URL_RE.sub(" ", value)
    value = _cc.convert(value)
    value = value.replace("\xa0", " ").replace("\u200b", "").replace("\ufeff", "")
    value = SPACE_RE.sub(" ", value)
    return value.strip()


def is_noise(text: str) -> bool:
    """广告 / 灌水判定。命中即丢弃，不进入分析。"""
    if not text:
        return True
    if NOISE_RE.search(text):
        return True
    # 去掉标点后不足 4 个汉字，视为灌水
    han = re.sub(r"[^\u4e00-\u9fff]", "", text)
    return len(han) < 4


def collapse_repeats(text: str) -> str:
    return REPEAT_RE.sub(r"\1", text)


@lru_cache(maxsize=1)
def _init_jieba() -> bool:
    jieba.setLogLevel(60)
    domain_words = (
        "滇池", "海埂", "石林", "翠湖", "九乡", "官渡", "斗南", "轿子雪山", "红土地",
        # 领域词：不分的话会碎成「牌/写」「汤/底」，污染关键词与聚类
        "红嘴鸥", "观鸥", "海埂大坝", "过桥米线", "小锅米线", "豆花米线", "汽锅鸡",
        "鲜花饼", "讲解牌", "观景台", "停车场", "索道", "栈道", "云海", "溶洞",
        "喀斯特", "世博园", "植物园", "小吃", "菌子",
    )
    for word in domain_words:
        if word.strip():
            jieba.add_word(word.strip(), freq=20000)
    return True


def tokenize(
    text: str, drop_stopwords: bool = True, min_len: int = 2
) -> list[str]:
    """分词并过滤。

    min_len 默认 2（关键词、向量化用），情感分析传 1，
    否则「差」「好」这类单字情感词会被过滤掉，导致「不差」判成中性。
    """
    _init_jieba()
    tokens: list[str] = []
    for raw in jieba.lcut(text or ""):
        word = raw.strip()
        if len(word) < min_len:
            continue
        if not re.search(r"[\u4e00-\u9fffA-Za-z]", word):
            continue
        if drop_stopwords and word in STOPWORDS:
            continue
        tokens.append(word)
    return tokens


def char_bigrams(text: str) -> set[str]:
    """字符二元组，用于 Jaccard 相似度。"""
    chars = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", text or "")
    if len(chars) < 2:
        return {chars} if chars else set()
    return {chars[i : i + 2] for i in range(len(chars) - 1)}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0
