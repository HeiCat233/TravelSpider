"""小红书解析器。

搜索页首屏数据由服务端注入 ``window.__INITIAL_STATE__``，不同版本的
嵌套路径并不固定，因此这里不绑定具体路径，而是递归查找含 ``noteId``
或 ``note_id`` 的字典节点。详情页拿不到首屏状态时，退化为 DOM 选择器。

约束与其它解析器一致：纯函数、不联网、解析不到就返回空列表。
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Iterator

from bs4 import BeautifulSoup

from collector.models import Review
from collector.parsers.common import (
    build_review,
    clean_text,
    normalize_date,
    stable_id,
)

STATE_RE = re.compile(
    r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\})\s*;?\s*</script>",
    re.S,
)
BASE = "https://www.xiaohongshu.com"


def parse_xiaohongshu(
    html: str,
    page_url: str = BASE + "/search_result?keyword=%E6%97%85%E8%A1%8C",
) -> list[Review]:
    """把搜索页或详情页 HTML 转成 Review 列表。"""
    state = _extract_state(html)
    rows: list[Review] = []
    seen: set[str] = set()

    for note in _walk_notes(state):
        review = _note_to_review(note, page_url)
        if review and review.review_id not in seen:
            seen.add(review.review_id)
            rows.append(review)

    if rows:
        return rows
    return _parse_dom(html, page_url)


def _extract_state(html: str) -> dict[str, Any]:
    match = STATE_RE.search(html or "")
    if not match:
        return {}
    raw = re.sub(r"\bundefined\b", "null", match.group(1))
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _walk_notes(node: Any) -> Iterator[dict[str, Any]]:
    if isinstance(node, dict):
        if "noteId" in node or "note_id" in node:
            yield node
        for value in node.values():
            yield from _walk_notes(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk_notes(value)


def _note_to_review(note: dict[str, Any], page_url: str) -> Review | None:
    note_id = str(note.get("noteId") or note.get("note_id") or "").strip()
    title = clean_text(note.get("title") or "")
    desc = clean_text(note.get("desc") or note.get("post_text") or "")
    text = desc or title
    if not text:
        return None

    user = note.get("user") or {}
    author = str(user.get("userId") or note.get("author_hash") or "")
    poi_id = author or stable_id("xhs", note_id or text)
    poi_name = clean_text(user.get("nickname") or title)[:40] or "小红书笔记"

    tags = _note_tags(note)
    category = "旅行" if any(k in tags for k in ("旅行", "旅游", "攻略", "露营")) else "美食"
    url = str(note.get("noteUrl") or note.get("note_url") or page_url)

    return build_review(
        source="xiaohongshu",
        poi_id=poi_id,
        poi_name=poi_name,
        text=text,
        rating=None,
        date=_note_date(note),
        url=url,
        city="云南",
        district="",
        category=category,
    )


def _note_date(note: dict[str, Any]) -> str:
    raw = note.get("time") or note.get("published_at") or note.get("createTime")
    if isinstance(raw, (int, float)):
        stamp = float(raw)
        if stamp > 1e12:
            stamp /= 1000
        try:
            return datetime.fromtimestamp(stamp).strftime("%Y-%m-%d")
        except (OSError, ValueError):
            return ""
    return normalize_date(str(raw or ""))


def _note_tags(note: dict[str, Any]) -> str:
    tags = note.get("tagList") or note.get("tags") or []
    if isinstance(tags, str):
        return tags
    if isinstance(tags, list):
        return " ".join(
            str(item.get("name") if isinstance(item, dict) else item)
            for item in tags
        )
    return ""


def _parse_dom(html: str, page_url: str) -> list[Review]:
    soup = BeautifulSoup(html, "lxml")
    rows: list[Review] = []
    for card in soup.select("section.note-item, div.note-item, div.note-card"):
        title = clean_text(_text(card.select_one("a.title, .title")))
        desc = clean_text(_text(card.select_one(".desc, .note-desc")))
        author = clean_text(_text(card.select_one(".author .name, .user-name")))
        link = card.select_one("a[href]")
        href = link.get("href", "") if link else page_url
        if href.startswith("/"):
            href = BASE + href
        review = build_review(
            source="xiaohongshu",
            poi_id=stable_id("xhs", author or href),
            poi_name=author or title,
            text=desc or title,
            rating=None,
            date="",
            url=href,
            city="云南",
            district="",
            category="旅行",
        )
        if review:
            rows.append(review)
    return rows


def _text(node) -> str:
    return node.get_text(strip=True) if node else ""
