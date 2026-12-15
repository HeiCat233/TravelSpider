"""携程（you.ctrip.com）景点/评论解析器。

携程列表页是 JS 渲染，requests 直接拿到的通常是壳页。
因此本解析器同时支持两种输入：
1. playwright 渲染后的完整 DOM：解析 `.list_wide_mod2 .list_mod2` 卡片；
2. 直连拿到的壳页：解析不到卡片，返回空列表，由调用方标记 blocked。

评论页结构（sight 详情评论）：
    <div class="comment-item">
      <span class="score">4.5</span>
      <p class="comment-content">……</p>
      <span class="time">2024-05-01</span>
    </div>
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

from collector.models import Review
from collector.parsers.common import (
    build_review,
    clean_text,
    normalize_date,
    stable_id,
    to_float,
)

BASE = "https://you.ctrip.com"


def parse_ctrip(html: str, page_url: str = BASE + "/sight/kunming29.html") -> list[Review]:
    soup = BeautifulSoup(html, "lxml")
    rows: list[Review] = []

    # 分支一：评论列表页
    comment_items = soup.select("div.comment-item, li.comment-item, div.commentList li")
    if comment_items:
        poi_name = clean_text(_text(soup.select_one("h1, .title_name")))
        poi_id = _poi_id(page_url)
        for item in comment_items:
            text = clean_text(_text(item.select_one(".comment-content, .comment_detail, p")))
            if not text:
                continue
            rating = to_float(_text(item.select_one(".score, .comment_score")))
            date = normalize_date(_text(item.select_one(".time, .comment_time")))
            review = build_review(
                source="ctrip-comment",
                poi_id=poi_id,
                poi_name=poi_name,
                text=text,
                rating=rating,
                date=date,
                url=page_url,
                category="景点",
            )
            if review:
                rows.append(review)
        return rows

    # 分支二：景点列表页
    cards = soup.select("div.list_mod2, li.list_item, div.sight-card")
    for card in cards:
        name_node = card.select_one("a.name, h3 a, a.title, a")
        name = clean_text(name_node.get_text() if name_node else "")
        if not name:
            continue
        href = name_node.get("href", "") if name_node else ""
        url = href if href.startswith("http") else (BASE + href if href else page_url)
        rating = to_float(_text(card.select_one(".score, .comment_score")))
        desc = clean_text(_text(card.select_one(".des, .sight_des, p")))
        body = desc or f"{name}（携程景点列表）"
        review = build_review(
            source="ctrip-list",
            poi_id=_poi_id(url) or stable_id("ct", name),
            poi_name=name,
            text=body,
            rating=rating,
            date="",
            url=url,
            category="景点",
        )
        if review:
            rows.append(review)
    return rows


def _text(node) -> str:
    return node.get_text(strip=True) if node else ""


def _poi_id(url: str) -> str:
    match = re.search(r"sight/(\w+?)\.html", url or "")
    return match.group(1) if match else ""
