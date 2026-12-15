"""买购网（maigoo）榜单页解析器。

页面结构（www.maigoo.com/top/446430.html）：
    <div class="rank-list">
      <dl class="rank-item">
        <dt><a href="...">云南石林</a></dt>
        <dd class="rank-score">综合指数 91.9</dd>
        <dd class="rank-desc">世界自然遗产喀斯特地貌奇观</dd>
      </dl>
    </div>
"""

from __future__ import annotations

from bs4 import BeautifulSoup

from collector.models import Review
from collector.parsers.common import build_review, clean_text, to_float

BASE = "https://www.maigoo.com"


def parse_maigoo(html: str, page_url: str = BASE + "/top/446430.html") -> list[Review]:
    soup = BeautifulSoup(html, "lxml")
    rows: list[Review] = []

    items = soup.select("dl.rank-item, li.rank-item, div.rank-item")
    if not items:
        items = soup.select("div.top-list li, ul.rank-list li")

    for index, item in enumerate(items, 1):
        name_node = item.select_one("dt a, h3 a, a.name, a")
        name = clean_text(name_node.get_text() if name_node else "")
        if not name:
            continue

        href = name_node.get("href", "") if name_node else ""
        url = href if href.startswith("http") else (BASE + href if href else page_url)
        score = to_float(clean_text(_text(item.select_one(".rank-score, .score"))))
        desc = clean_text(_text(item.select_one(".rank-desc, dd.desc")))

        body = desc or f"{name}，买购网昆明榜单第 {index} 位"
        review = build_review(
            source="maigoo-list",
            poi_id=f"mg-{index:03d}",
            poi_name=name,
            text=body,
            # 买购综合指数是 100 分制，折到 5 分制
            rating=round(score / 20, 2) if score is not None else None,
            date="",
            url=url,
            category="景点",
        )
        if review:
            rows.append(review)

    return rows


def _text(node) -> str:
    return node.get_text(strip=True) if node else ""
