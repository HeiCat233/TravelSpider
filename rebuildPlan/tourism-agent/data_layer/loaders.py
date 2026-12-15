# -*- coding: utf-8 -*-
"""
CSV 装载与行转换。

规矩：读表、补列、清洗只在这里做；别的地方不许再 `open("data/xxx.csv")`。
换真实景点数据只需要替换 data 目录里的三张表，接口不动。
"""

import csv
from functools import lru_cache
from pathlib import Path

from config.settings import settings
from contracts.review import Review


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


@lru_cache(maxsize=1)
def load_reviews() -> tuple[dict, ...]:
    """评论主表。兼容旧表头 `comment_id`，统一补 `review_id`。"""
    rows = _read_csv(settings.data_dir / "kunming_reviews.csv")
    for r in rows:
        r["review_id"] = r.get("review_id") or r.get("comment_id") or ""
    return tuple(rows)


@lru_cache(maxsize=1)
def load_aspects() -> tuple[dict, ...]:
    """规则法方面基线表（实验一的对照基线）。"""
    rows = _read_csv(settings.data_dir / "aspects_baseline.csv")
    for a in rows:
        a["review_id"] = a.get("review_id") or a.get("comment_id") or ""
    return tuple(rows)


def reviews_from_rows(rows: list[dict]) -> list[Review]:
    """把 CSV 行转换成 Review 对象，跳过不合规的。"""
    out = []
    for r in rows:
        if not r.get("review_id") or not (r.get("text") or "").strip():
            continue
        out.append(Review(
            review_id=str(r["review_id"]),
            object_name=r.get("object_name", "") or "",
            category=r.get("category", "") or "酒店",
            region=r.get("region", "") or "",
            comment_date=r.get("comment_date", "") or "",
            rating=int(r["rating"]) if str(r.get("rating", "")).strip().isdigit() else None,
            text=str(r["text"]).strip(),
        ))
    return out