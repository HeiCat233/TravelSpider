"""穷游网解析器。

页面结构（place.qyer.com 景点列表）：
    <div class="poi-list">
      <div class="poi-item">
        <a class="poi-name" href="/kunming/poi/123/">滇池</a>
        <span class="poi-score">8.4</span>
        <span class="poi-comment">69条点评</span>
        <p class="poi-desc">高原明珠……</p>
      </div>
    </div>

穷游列表页本身不带评论正文，只有 POI 摘要。这里把摘要落成一条
「POI 描述型评论」，source 记为 qyer-list，便于和详情页评论区分。
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

from collector.models import Review
from collector.parsers.common import build_review, clean_text, stable_id, to_float, to_int

BASE = "https://place.qyer.com"


def parse_qyer(html: str, page_url: str = BASE + "/kunming/sight/") -> list[Review]:
    soup = BeautifulSoup(html, "lxml")
    rows: list[Review] = []

    items = soup.select("div.poi-item, li.poi-item, div.sight-item")
    if not items:
        # 退化路径：直接从标题链接里抽，至少保证名称不丢
        items = soup.select("a.poi-name, a.sight-name")

    for item in items:
        if item.name == "a":
            name_node = item
            score = None
            comment_count = None
            desc = ""
            href = item.get("href", "")
        else:
            name_node = item.select_one("a.poi-name, a.sight-name, h3 a, a")
            score = to_float(_text(item.select_one(".poi-score, .score")))
            comment_count = to_int(_text(item.select_one(".poi-comment, .comment-count")))
            desc = clean_text(_text(item.select_one(".poi-desc, p.desc")))
            href = name_node.get("href", "") if name_node else ""

        name = clean_text(name_node.get_text() if name_node else "")
        if not name:
            continue

        poi_id = _poi_id(href) or _slug(name)
        url = href if href.startswith("http") else BASE + href if href else page_url

        body = desc
        if not body:
            # 没有描述时用结构化摘要作为正文，避免空记录
            bits = [f"{name}"]
            if score is not None:
                bits.append(f"穷游评分 {score}/10")
            if comment_count is not None:
                bits.append(f"{comment_count} 条点评")
            body = "，".join(bits)

        review = build_review(
            source="qyer-list",
            poi_id=poi_id,
            poi_name=name,
            text=body,
            # 穷游 10 分制，统一折到 5 分制
            rating=round(score / 2, 2) if score is not None else None,
            date="",
            url=url,
            category="景点",
        )
        if review:
            rows.append(review)

    return rows


def _text(node) -> str:
    return node.get_text(strip=True) if node else ""


def _poi_id(href: str) -> str:
    match = re.search(r"/poi/(\d+)", href or "")
    return match.group(1) if match else ""


def _slug(name: str) -> str:
    return stable_id("qy", name)
