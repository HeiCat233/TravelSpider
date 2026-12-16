"""把清洗后的评论聚合成前端直接可用的 JSON。

产物清单（写入 data/processed/agg/）：
- overview.json   总量、评分分布、来源分布、月度趋势
- district.json   区县 x 类别 x 平均分
- sentiment.json  情感分布与交叉
- keywords.json   TF-IDF Top50
- topics.json     K-Means 聚类 + PCA 散点
- poi.json        POI 榜单
- cooccur.json    POI 共现关系
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from collector import config
from collector.models import Review
from processing import kmeans as km
from processing import sentiment, tfidf


def _write(name: str, payload: dict | list) -> Path:
    out_dir = config.ensure_dir("data/processed/agg")
    path = out_dir / f"{name}.json"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    return path


def _rating_bucket(rating: float | None) -> str:
    if rating is None:
        return "未评分"
    if rating >= 4.5:
        return "4.5-5"
    if rating >= 4.0:
        return "4.0-4.5"
    if rating >= 3.0:
        return "3.0-4.0"
    if rating >= 2.0:
        return "2.0-3.0"
    return "1.0-2.0"


def _length_bucket(length: int) -> str:
    if length < 100:
        return "<100"
    if length < 300:
        return "100-300"
    if length < 600:
        return "300-600"
    if length < 1000:
        return "600-1000"
    return ">=1000"


def build_overview(reviews: list[Review]) -> dict:
    ratings = [r.rating for r in reviews if r.rating is not None]
    months = Counter(r.date[:7] for r in reviews if r.date)
    lengths = sorted(len(r.text) for r in reviews)
    scenic = set((config.poi_alias().get("aliases") or {}).keys())
    poi_keys = {getattr(r, "poi_key", r.poi_name) for r in reviews}
    poi_count = len({key for key in poi_keys if key in scenic})
    peak = max(months.items(), key=lambda kv: kv[1]) if months else None
    provinces = {r.district for r in reviews if r.district and r.district != "未知"}
    return {
        "total": len(reviews),
        "avg_rating": round(float(np.mean(ratings)), 3) if ratings else None,
        "rated_count": len(ratings),
        "rating_buckets": dict(Counter(_rating_bucket(r.rating) for r in reviews)),
        "source_counts": dict(Counter(r.source for r in reviews)),
        "category_counts": dict(Counter(r.category or "未分类" for r in reviews)),
        "monthly": [{"month": m, "count": c} for m, c in sorted(months.items())],
        "poi_count": poi_count,
        "avg_text_len": round(float(np.mean(lengths)), 1) if lengths else 0,
        "p90_text_len": lengths[int(round(0.9 * (len(lengths) - 1)))] if lengths else 0,
        "length_buckets": dict(Counter(_length_bucket(len(r.text)) for r in reviews)),
        "months_count": len(months),
        "province_count": len(provinces),
        "peak_month": {"month": peak[0], "count": peak[1]} if peak else None,
    }


def build_district(reviews: list[Review]) -> dict:
    grouped: dict[str, dict] = defaultdict(lambda: {"count": 0, "sum": 0.0, "rated": 0})
    for review in reviews:
        # 空值统一归「未知」，前端客源地榜会过滤掉，避免把酒店评论的行政区混进客源地
        district = (review.district or "").strip() or "未知"
        item = grouped[district]
        item["count"] += 1
        if review.rating is not None:
            item["sum"] += review.rating
            item["rated"] += 1

    rows = []
    for district, item in grouped.items():
        avg = round(item["sum"] / item["rated"], 2) if item["rated"] else None
        rows.append({"district": district, "count": item["count"], "avg_rating": avg})
    rows.sort(key=lambda row: -row["count"])
    return {"rows": rows}


def build_sentiment(reviews: list[Review]) -> dict:
    labels = Counter()
    by_poi: dict[str, Counter] = defaultdict(Counter)
    by_month: dict[str, Counter] = defaultdict(Counter)
    scores: list[float] = []

    scenic = set((config.poi_alias().get("aliases") or {}).keys())
    for review in reviews:
        # clean 阶段已算好挂在对象上；build 独立跑时才会现算
        result = getattr(review, "sentiment_cache", None) or sentiment.analyze(review.text)
        labels[result.label] += 1
        scores.append(result.score)
        poi_key = getattr(review, "poi_key", review.poi_name)
        if poi_key in scenic:
            by_poi[poi_key][result.label] += 1
        if review.date:
            by_month[review.date[:7]][result.label] += 1

    poi_rows = [
        {
            "poi": poi,
            "positive": counter.get("positive", 0),
            "neutral": counter.get("neutral", 0),
            "negative": counter.get("negative", 0),
            "total": sum(counter.values()),
        }
        for poi, counter in by_poi.items()
    ]
    poi_rows.sort(key=lambda row: -row["total"])

    return {
        "distribution": dict(labels),
        "avg_score": round(float(np.mean(scores)), 4) if scores else None,
        "by_poi": poi_rows[:50],
        "by_month": [
            {"month": month, **dict(counter)} for month, counter in sorted(by_month.items())
        ],
    }


def build_keywords(reviews: list[Review], k: int = 50) -> dict:
    texts = [r.text for r in reviews]
    words = tfidf.top_keywords(texts, k=k)
    return {"keywords": [{"word": w, "weight": round(s, 4)} for w, s in words]}


def build_topics(reviews: list[Review], k: int | None = None) -> dict:
    settings = config.settings().get("process") or {}
    k = k or int(settings.get("kmeans_k", 5))
    max_features = int(settings.get("tfidf_max_features", 3000))
    seed = int(settings.get("random_seed", 42))

    if len(reviews) < k:
        return {"k": 0, "clusters": [], "scatter": []}

    # 超过采样上限时按固定种子抽样子集训练：
    # 矩阵是 n_samples x max_features 的稠密矩阵，
    # 全量三万条在 3000 维下要 700MB+ 内存，主题代表性对样本量并不敏感。
    cap = int(settings.get("kmeans_sample_cap", 12000))
    sample_reviews = reviews
    if len(reviews) > cap:
        rng = np.random.default_rng(seed)
        idx = rng.choice(len(reviews), size=cap, replace=False)
        idx.sort()
        sample_reviews = [reviews[i] for i in idx]

    texts = [r.text for r in sample_reviews]
    model, matrix = tfidf.build_model(texts, max_features)
    if matrix.size == 0:
        return {"k": 0, "clusters": [], "scatter": []}

    labels, centers, inertia = km.kmeans(
        matrix,
        k=k,
        max_iter=int(settings.get("kmeans_max_iter", 200)),
        tol=float(settings.get("kmeans_tol", 1e-4)),
        seed=seed,
    )
    points = km.pca_2d(matrix)

    clusters = []
    for cluster_id in range(centers.shape[0]):
        member_idx = np.where(labels == cluster_id)[0]
        if member_idx.size == 0:
            continue
        centroid = matrix[member_idx].mean(axis=0)
        terms = model.top_terms(centroid, k=8)
        clusters.append(
            {
                "id": int(cluster_id),
                "size": int(member_idx.size),
                "terms": [{"word": w, "weight": round(s, 4)} for w, s in terms],
                "sample": reviews[int(member_idx[0])].text[:120],
            }
        )
    clusters.sort(key=lambda c: -c["size"])

    scatter = [
        {
            "x": round(float(points[i, 0]), 4),
            "y": round(float(points[i, 1]), 4),
            "cluster": int(labels[i]),
            "poi": getattr(sample_reviews[i], "poi_key", sample_reviews[i].poi_name),
        }
        for i in range(min(len(sample_reviews), 3000))
    ]
    return {
        "k": len(clusters),
        "inertia": round(inertia, 4),
        "sample_size": len(sample_reviews),
        "total": len(reviews),
        "clusters": clusters,
        "scatter": scatter,
    }


def build_poi(reviews: list[Review], top: int = 100) -> dict:
    """景点提及榜。

    只统计 poi_alias 中登记的标准景点：没有命中任何景点的笔记归入
    「综合文旅」，不进入榜单，避免一个大桶淹没真实景点。
    """
    scenic = set((config.poi_alias().get("aliases") or {}).keys())
    grouped: dict[str, dict] = defaultdict(
        lambda: {"name": "", "count": 0, "sum": 0.0, "rated": 0, "district": "", "category": ""}
    )
    for review in reviews:
        key = getattr(review, "poi_key", review.poi_name)
        if key not in scenic:
            continue
        item = grouped[key]
        item["name"] = item["name"] or review.poi_name
        item["district"] = item["district"] or review.district
        item["category"] = item["category"] or review.category
        item["count"] += 1
        if review.rating is not None:
            item["sum"] += review.rating
            item["rated"] += 1

    rows = [
        {
            "poi": key,
            # 展示名用归一后的标准名：跨源合并后原始写法不再代表 POI 本体
            "name": key,
            "count": item["count"],
            "avg_rating": round(item["sum"] / item["rated"], 2) if item["rated"] else None,
            "district": item["district"],
            "category": item["category"],
            "share": round(item["count"] / max(len(reviews), 1), 4),
        }
        for key, item in grouped.items()
    ]
    rows.sort(key=lambda row: (-row["count"], -(row["avg_rating"] or 0)))
    return {"rows": rows[:top]}


def build_cooccur(reviews: list[Review], min_support: int = 2, top: int = 60) -> dict:
    """POI 共现：同一条评论里提到的两个 POI 记为一次共现。"""
    alias = config.poi_alias().get("aliases") or {}
    names = list(alias.keys())

    pair_counts: Counter[tuple[str, str]] = Counter()
    single_counts: Counter[str] = Counter()

    for review in reviews:
        text = review.text
        mentioned = sorted({name for name in names if name in text})
        for name in mentioned:
            single_counts[name] += 1
        for i in range(len(mentioned)):
            for j in range(i + 1, len(mentioned)):
                pair_counts[(mentioned[i], mentioned[j])] += 1

    total = max(len(reviews), 1)
    links = []
    for (a, b), count in pair_counts.most_common(top):
        if count < min_support:
            continue
        support = count / total
        lift = support / max(
            (single_counts[a] / total) * (single_counts[b] / total), 1e-9
        )
        links.append(
            {"source": a, "target": b, "count": count, "lift": round(lift, 3)}
        )
    nodes = [{"name": name, "value": count} for name, count in single_counts.most_common(top)]
    return {"nodes": nodes, "links": links}


def build_all(reviews: list[Review]) -> dict[str, Path]:
    return {
        "overview": _write("overview", build_overview(reviews)),
        "district": _write("district", build_district(reviews)),
        "sentiment": _write("sentiment", build_sentiment(reviews)),
        "keywords": _write("keywords", build_keywords(reviews)),
        "topics": _write("topics", build_topics(reviews)),
        "poi": _write("poi", build_poi(reviews)),
        "cooccur": _write("cooccur", build_cooccur(reviews)),
    }
