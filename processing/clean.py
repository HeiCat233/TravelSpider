"""清洗流水线：读取 raw JSONL → 归一 → 过滤 → 去重 → 落 processed。"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from collector import config
from collector.models import Review
from processing.dedup import dedup_reviews, normalize_poi_name
from processing.sentiment import analyze
from processing.text import collapse_repeats, is_noise, normalize


@dataclass
class CleanStats:
    collected: int = 0
    input_rows: int = 0
    dropped_empty: int = 0
    dropped_too_short: int = 0
    dropped_too_long: int = 0
    dropped_noise: int = 0
    dropped_duplicate: int = 0
    kept: int = 0
    missing_rating: int = 0
    missing_date: int = 0
    sources: dict[str, int] = field(default_factory=dict)
    categories: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "collected": self.collected,
            "input_rows": self.input_rows,
            "dropped_empty": self.dropped_empty,
            "dropped_too_short": self.dropped_too_short,
            "dropped_too_long": self.dropped_too_long,
            "dropped_noise": self.dropped_noise,
            "dropped_duplicate": self.dropped_duplicate,
            "kept": self.kept,
            "missing_rating": self.missing_rating,
            "missing_date": self.missing_date,
            "sources": self.sources,
            "categories": self.categories,
            "dedup_rate": round(self.dropped_duplicate / self.input_rows, 4)
            if self.input_rows
            else 0.0,
        }


def load_raw(raw_dir: Path | None = None) -> list[Review]:
    raw_dir = raw_dir or config.get_path("raw_dir")
    rows: list[Review] = []
    if not raw_dir.exists():
        return rows
    for path in sorted(raw_dir.glob("*.jsonl")):
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(Review.from_dict(json.loads(line)))
                except json.JSONDecodeError:
                    continue
    return rows


def _normalize_rating(rating: float | None) -> float | None:
    """把 10 分制（携程）折算成 5 分制，越界值视为缺失。

    跨源分数量纲不一致时不折算，聚合出的平均分会整体偏高。
    """
    if rating is None:
        return None
    try:
        value = float(rating)
    except (TypeError, ValueError):
        return None
    if value <= 0:
        return None
    if value <= 5:
        return round(value, 2)
    if value <= 10:
        return round(value / 2, 2)
    return None


def clean_reviews(reviews: list[Review]) -> tuple[list[Review], CleanStats]:
    settings = config.settings().get("process") or {}
    min_len = int(settings.get("min_text_len", 6))
    max_len = int(settings.get("max_text_len", 2000))

    stats = CleanStats(input_rows=len(reviews))
    stage: list[Review] = []

    for review in reviews:
        body = collapse_repeats(normalize(review.text))
        if not body:
            stats.dropped_empty += 1
            continue
        if len(body) < min_len:
            stats.dropped_too_short += 1
            continue
        if len(body) > max_len:
            stats.dropped_too_long += 1
            continue
        if is_noise(body):
            stats.dropped_noise += 1
            continue

        review.text = body
        review.poi_name = review.poi_name.strip() or "未知地点"
        stage.append(review)

    deduped, dedup_stats = dedup_reviews(stage)
    stats.dropped_duplicate = dedup_stats["near_dup"] + dedup_stats["exact_dup"]

    for review in deduped:
        review.poi_key = normalize_poi_name(review.poi_name)  # type: ignore[attr-defined]
        review.rating = _normalize_rating(review.rating)
        if review.rating is None:
            stats.missing_rating += 1
        if not review.date:
            stats.missing_date += 1
        # 情感在这里算一次挂到对象上，聚合与落盘复用，
        # 否则同一份语料要被 jieba 分三遍。
        review.sentiment_cache = analyze(review.text)  # type: ignore[attr-defined]

    stats.kept = len(deduped)
    stats.sources = dict(Counter(r.source for r in deduped))
    stats.categories = dict(Counter(r.category or "未分类" for r in deduped))
    return deduped, stats


def save_processed(reviews: list[Review], stats: CleanStats) -> Path:
    out_dir = config.ensure_dir("data/processed")
    if not stats.collected:
        raw_dir = config.get_path("raw_dir")
        total = 0
        for meta_path in sorted(raw_dir.glob("*.meta.json")):
            try:
                total += int(json.loads(meta_path.read_text(encoding="utf-8")).get("input_rows", 0))
            except (OSError, ValueError, json.JSONDecodeError):
                continue
        stats.collected = total or stats.input_rows
    out_path = out_dir / "reviews_clean.jsonl"
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        for review in reviews:
            payload = review.to_dict()
            payload["poi_key"] = getattr(review, "poi_key", "")
            # 情感在 clean_reviews 里已算好挂在对象上，这里只落盘。
            result = getattr(review, "sentiment_cache", None)
            if result is None:
                result = analyze(review.text)
            payload["sentiment"] = result.label
            payload["sentiment_score"] = round(result.score, 4)
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")

    with open(out_dir / "quality_report.json", "w", encoding="utf-8") as fh:
        json.dump(stats.to_dict(), fh, ensure_ascii=False, indent=2)
    return out_path
