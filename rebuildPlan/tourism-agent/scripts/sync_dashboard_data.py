# -*- coding: utf-8 -*-
"""把当前已收集的全部有效语料同步到数据大屏（web/assets/agg/*.json）。

数据源（只读）：
  1. tourism-agent/data/kunming_reviews.csv     问答主表酒店评论（对象/时间为规则合成）
  2. spider/data/processed/reviews_clean.jsonl  小红书文旅笔记
  3. tourism-agent/data/xhs_notes.csv           云南小红书笔记

不并入：
  - rednote_travel.csv  814 条中 783 条为其他地区，与云南文旅无关
  - trip_zh_reviews.csv 已并入问答主表，避免重复
  - xhs_poi.csv         聚合表，没有评论文本

产物：
  spider/data/processed/reviews_all.jsonl   合并语料（含情感字段，供复现）
  spider/data/processed/agg/*.json          大屏聚合产物（覆盖）
  tourism-agent/web/assets/agg/*.json       前端静态副本（覆盖）
覆盖前原 agg 备份到 spider/backup/agg_before_sync_20261216/。
"""

from __future__ import annotations

import csv
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]      # spider 根目录
AGENT = Path(__file__).resolve().parents[1]     # tourism-agent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collector.models import Review  # noqa: E402
from processing.aggregate import build_all  # noqa: E402
from processing.dedup import normalize_poi_name  # noqa: E402
from processing.sentiment import SentimentResult  # noqa: E402


def _sent(label: str, score: float) -> SentimentResult:
    return SentimentResult(score=score, label=label,
                           positive_hits=0, negative_hits=0, negated=0)


def load_hotel_reviews() -> list[Review]:
    path = AGENT / "data" / "kunming_reviews.csv"
    out: list[Review] = []
    with path.open(encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            text = (row.get("text") or "").strip()
            if not text:
                continue
            polarity = row.get("overall_polarity") or ""
            label = "negative" if polarity == "负面" else "positive"
            rating = row.get("rating") or ""
            rev = Review(
                review_id="H" + (row.get("comment_id") or ""),
                poi_id="",
                poi_name=(row.get("object_name") or "").strip(),
                city="昆明",
                district="",              # 酒店评论的 region 是行政区，不是客源地，避免污染客源地榜
                category="酒店",
                rating=float(rating) if rating else None,
                text=text,
                date=(row.get("comment_date") or "").strip(),
                source=(row.get("source") or "").strip(),
                crawl_ts="",
                url="",
                poi_key="",               # 酒店对象不属于景点榜单
            )
            rev.sentiment_cache = _sent(label, 0.8 if label == "positive" else -0.8)  # type: ignore[attr-defined]
            out.append(rev)
    return out


def load_xhs_clean() -> list[Review]:
    path = ROOT / "data" / "processed" / "reviews_clean.jsonl"
    out: list[Review] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            rev = Review.from_dict(row)
            if not rev.text.strip():
                continue
            label = row.get("sentiment") or "neutral"
            try:
                score = float(row.get("sentiment_score") or 0.0)
            except (TypeError, ValueError):
                score = 0.0
            rev.sentiment_cache = _sent(label, score)  # type: ignore[attr-defined]
            out.append(rev)
    return out


def load_xhs_yn() -> list[Review]:
    path = AGENT / "data" / "xhs_notes.csv"
    out: list[Review] = []
    with path.open(encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            text = (row.get("text") or "").strip()
            if not text:
                continue
            obj = (row.get("object_name") or "").strip()
            neg = str(row.get("negative_flag") or "0") == "1"
            rev = Review(
                review_id="X" + (row.get("note_id") or ""),
                poi_id="",
                poi_name=obj,
                city="云南",
                district=(row.get("ip_province") or "").strip(),
                category=(row.get("category") or "").strip(),
                rating=None,
                text=text,
                date=(row.get("published_at") or "")[:10],
                source="xiaohongshu_yn",
                crawl_ts="",
                url=(row.get("note_url") or "").strip(),
                poi_key=normalize_poi_name(obj),
            )
            rev.sentiment_cache = _sent("negative" if neg else "positive",
                                        -0.5 if neg else 0.5)  # type: ignore[attr-defined]
            out.append(rev)
    return out


def dedup_text(rows: list[Review]) -> list[Review]:
    seen: set[str] = set()
    out: list[Review] = []
    for rev in rows:
        key = rev.text.strip()
        if key in seen:
            continue
        seen.add(key)
        out.append(rev)
    return out


def backup_agg(src: Path, tag: str) -> Path:
    dst = ROOT / "backup" / tag
    # 只保留首次备份（同步前的原始 3,258 条版本），重复运行不覆盖
    if src.exists() and not (dst.exists() and any(dst.glob("*.json"))):
        dst.mkdir(parents=True, exist_ok=True)
        for f in src.glob("*.json"):
            shutil.copy2(f, dst / f.name)
    return dst


def main() -> int:
    hotel = load_hotel_reviews()
    xhs = load_xhs_clean()
    yn = load_xhs_yn()
    reviews = dedup_text(hotel + xhs + yn)
    print(f"酒店评论 {len(hotel)} + 小红书笔记 {len(xhs)} + 云南笔记 {len(yn)}"
          f" -> 去重后 {len(reviews)}")

    processed = ROOT / "data" / "processed"
    processed.mkdir(parents=True, exist_ok=True)
    all_path = processed / "reviews_all.jsonl"
    with all_path.open("w", encoding="utf-8", newline="\n") as fh:
        for rev in reviews:
            cache = getattr(rev, "sentiment_cache", None)
            payload = rev.to_dict()
            payload["sentiment"] = getattr(cache, "label", "")
            payload["sentiment_score"] = round(getattr(cache, "score", 0.0), 4)
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
    print(f"合并语料 -> {all_path}")

    agg_dir = processed / "agg"
    web_agg = AGENT / "web" / "assets" / "agg"
    backup_agg(agg_dir, "agg_before_sync_20261216")
    backup_agg(web_agg, "agg_web_before_sync_20261216")

    outputs = build_all(reviews)
    web_agg.mkdir(parents=True, exist_ok=True)
    for name, src in outputs.items():
        shutil.copy2(src, web_agg / src.name)

    print("来源:", dict(Counter(r.source for r in reviews)))
    print("类别:", dict(Counter(r.category for r in reviews)))
    labels = Counter(getattr(getattr(r, "sentiment_cache", None), "label", "")
                     for r in reviews)
    print("情感:", dict(labels))
    print("已同步 agg ->", web_agg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
