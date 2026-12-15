"""解析器共用的工具函数。"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime

from collector.models import Review

SPACE_RE = re.compile(r"[\s\u3000]+")
HTML_TAG_RE = re.compile(r"<[^>]+>")
DATE_PATTERNS = [
    (re.compile(r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})"), "%Y-%m-%d"),
    (re.compile(r"(\d{4})[-/年](\d{1,2})月?"), "%Y-%m"),
    (re.compile(r"(\d{1,2})[-/月](\d{1,2})"), "%m-%d"),
]


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    text = HTML_TAG_RE.sub(" ", value)
    text = text.replace("\xa0", " ").replace("\u200b", "")
    text = SPACE_RE.sub(" ", text)
    return text.strip()


def to_float(value: str | None) -> float | None:
    if value is None:
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", str(value))
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


def to_int(value: str | None) -> int | None:
    if value is None:
        return None
    digits = re.sub(r"[^\d]", "", str(value))
    return int(digits) if digits else None


def normalize_date(value: str | None, fallback_year: int | None = None) -> str:
    """尽量把各种日期写法统一成 YYYY-MM-DD / YYYY-MM / 空串。"""
    if not value:
        return ""
    raw = clean_text(value)
    for pattern, fmt in DATE_PATTERNS:
        match = pattern.search(raw)
        if not match:
            continue
        parts = match.groups()
        if fmt == "%Y-%m-%d":
            y, m, d = (int(p) for p in parts)
            return _safe_date(y, m, d)
        if fmt == "%Y-%m":
            y, m = (int(p) for p in parts)
            return _safe_date(y, m, 1)[:7]
        if fallback_year:
            m, d = (int(p) for p in parts)
            return _safe_date(fallback_year, m, d)
        return ""
    return ""


def _safe_date(year: int, month: int, day: int) -> str:
    try:
        return datetime(year, month, day).strftime("%Y-%m-%d")
    except ValueError:
        return ""


def make_review_id(source: str, poi_id: str, text: str, date: str) -> str:
    """评论主键：来源 + POI + 日期 + 正文 的短哈希，保证同一条重复抓取时稳定。"""
    digest = hashlib.sha1(
        f"{source}|{poi_id}|{date}|{text}".encode("utf-8")
    ).hexdigest()[:16]
    return f"{source}-{digest}"


def stable_id(prefix: str, value: str, width: int = 8) -> str:
    """生成跨进程稳定的短标识。

    内置 hash() 对 str 每个进程随机加盐（PYTHONHASHSEED），同一份输入
    两次运行会得到不同值，POI 聚合结果因此无法复现。这里用 MD5 前若干位。
    """
    digest = hashlib.md5(value.encode("utf-8")).hexdigest()[:width]
    return f"{prefix}-{digest}"


def build_review(
    *,
    source: str,
    poi_id: str,
    poi_name: str,
    text: str,
    rating: float | None,
    date: str,
    url: str,
    city: str = "昆明",
    district: str = "",
    category: str = "景点",
) -> Review | None:
    """构造 Review；正文为空时返回 None，避免产生空壳记录。"""
    body = clean_text(text)
    if not body:
        return None
    return Review(
        review_id=make_review_id(source, poi_id, body, date),
        poi_id=poi_id,
        poi_name=clean_text(poi_name),
        city=city,
        district=district,
        category=category,
        rating=rating,
        text=body,
        date=date,
        source=source,
        crawl_ts=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        url=url,
    )
