"""大众点评解析器。

点评页面带字体反爬（CSS sprite / 自定义字体），纯文本解析会得到乱码数字。
因此解析器只负责抽「结构上能确认」的字段，遇到字体混淆时把 rating 置空，
由下游清洗阶段统一标记为缺失，不做任何猜测性填充。
"""

from __future__ import annotations

from bs4 import BeautifulSoup

from collector.models import Review
from collector.parsers.common import (
    build_review,
    clean_text,
    normalize_date,
    stable_id,
    to_float,
)

BASE = "https://www.dianping.com"


def parse_dianping(html: str, page_url: str = BASE + "/kunming/ch10") -> list[Review]:
    soup = BeautifulSoup(html, "lxml")
    rows: list[Review] = []

    items = soup.select("div.comment-item, li.comment-item, div.review-item")
    if not items:
        return rows

    poi_name = clean_text(_text(soup.select_one("h1, .shop-name")))
    for item in items:
        text = clean_text(_text(item.select_one(".comment-txt, .review-words, p")))
        if not text:
            continue
        raw_score = clean_text(_text(item.select_one(".comment-rst .rst, .score")))
        # 字体反爬常见表现：评分节点里是私用区字符或空
        rating = to_float(raw_score) if _looks_numeric(raw_score) else None
        date = normalize_date(_text(item.select_one(".comment-time, .time")))
        review = build_review(
            source="dianping-comment",
            poi_id=stable_id("dp", poi_name) if poi_name else "dp-unknown",
            poi_name=poi_name,
            text=text,
            rating=rating,
            date=date,
            url=page_url,
            category="餐饮",
        )
        if review:
            rows.append(review)
    return rows


def _text(node) -> str:
    return node.get_text(strip=True) if node else ""


def _looks_numeric(value: str) -> bool:
    if not value:
        return False
    # 私用区字符（U+E000-U+F8FF）是字体反爬的典型特征
    if any("\ue000" <= ch <= "\uf8ff" for ch in value):
        return False
    return any(ch.isdigit() for ch in value)


