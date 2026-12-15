"""端到端：构造小样本 -> 清洗 -> 聚合，校验产物结构。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from collector import config
from collector.models import Review, dump_jsonl
from processing import aggregate
from processing.clean import clean_reviews, load_raw, save_processed


def _make_reviews() -> list[Review]:
    texts = [
        ("滇池", "西山区", "滇池风景非常漂亮，冬天有很多红嘴鸥，值得一去。", 4.8),
        ("滇池", "西山区", "海埂大坝看日落很美，交通也方便。", 4.6),
        ("石林", "石林县", "石林喀斯特地貌壮观，拍照很出片。", 4.7),
        ("石林", "石林县", "门票有点贵，人太多，排队很久。", 3.2),
        ("翠湖", "五华区", "翠湖公园免费开放，春天有郁金香。", 4.5),
        ("九乡", "宜良县", "九乡溶洞地下暗河很凉快，夏天来舒服。", 4.4),
        ("民族村", "西山区", "云南民族村一天能看多个民族村寨，有意思。", 4.3),
        ("官渡", "官渡区", "官渡古镇小吃很多，官渡粑粑好吃。", 4.1),
        ("讲武堂", "五华区", "讲武堂建筑很美，历史氛围浓。", 4.6),
        ("斗南", "呈贡区", "斗南花市鲜花便宜，买了一大把玫瑰。", 4.7),
    ]
    return [
        Review(
            review_id=f"t{i}",
            poi_id=f"p{i}",
            poi_name=name,
            city="昆明",
            district=district,
            category="景点",
            rating=rating,
            text=text,
            date=f"2024-0{(i % 9) + 1}-15",
            source="unit",
            crawl_ts="",
            url="",
        )
        for i, (name, district, text, rating) in enumerate(texts)
    ]


def test_pipeline_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ensure_dir", lambda name: _ensure(tmp_path, name))
    monkeypatch.setattr(config, "get_path", lambda key: _path_for(tmp_path, key))

    reviews = _make_reviews()
    raw_dir = _ensure(tmp_path, "data/raw")
    dump_jsonl(reviews, str(raw_dir / "unit.jsonl"))

    loaded = load_raw(raw_dir)
    assert len(loaded) == 10

    cleaned, stats = clean_reviews(loaded)
    assert stats.kept >= 8
    save_processed(cleaned, stats)

    outputs = aggregate.build_all(cleaned)
    assert "overview" in outputs
    overview = json.loads(Path(outputs["overview"]).read_text(encoding="utf-8"))
    assert overview["total"] == len(cleaned)
    assert overview["avg_rating"] is not None

    sentiment = json.loads(Path(outputs["sentiment"]).read_text(encoding="utf-8"))
    assert set(sentiment["distribution"]).issubset({"positive", "neutral", "negative"})

    topics = json.loads(Path(outputs["topics"]).read_text(encoding="utf-8"))
    assert topics["k"] <= 5

    # 情感在清洗阶段就写好，接口不再重复分词
    clean_path = _path_for(tmp_path, "processed_dir") / "reviews_clean.jsonl"
    first = json.loads(clean_path.read_text(encoding="utf-8").splitlines()[0])
    assert first["sentiment"] in {"positive", "neutral", "negative"}
    assert -1.0 <= first["sentiment_score"] <= 1.0


def _ensure(root: Path, name: str) -> Path:
    path = root / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def _path_for(root: Path, key: str) -> Path:
    mapping = {
        "raw_dir": "data/raw",
        "processed_dir": "data/processed",
        "agg_dir": "data/processed/agg",
        "db_path": "data/kunming.db",
    }
    return root / mapping.get(key, key)
