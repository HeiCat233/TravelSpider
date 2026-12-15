# -*- coding: utf-8 -*-
"""
对外入口：analyze_reviews()

职责：批处理、缓存、失败处理、并发。
不做语义判断，语义全在 detector 里。
"""

import hashlib
import time
from typing import Iterable

from absa import detector
from absa.cache import open_cache
from config.settings import settings
from contracts.enums import PROMPT_VERSION
from contracts.review import AspectItem, Review, ReviewAnalysis
from core import llm


# ---------------------------------------------------------------- 缓存
def _key(review: Review, prompt_version: str, engine: str) -> str:
    h = hashlib.md5(f"{review.review_id}|{review.text}".encode("utf-8")).hexdigest()[:12]
    return f"{h}|{prompt_version}|{engine}"


def _load_cache():
    """返回 dict-like 的 SQLite 缓存（首次调用会把旧 jsonl 迁进来）。"""
    try:
        return open_cache()
    except Exception:
        return None


# ---------------------------------------------------------------- 去重
_RANK = {"negative": 3, "neutral": 2, "positive": 1}


def _dedupe(analysis: ReviewAnalysis) -> ReviewAnalysis:
    """
    同一条评论里同一个方面只保留一条。
    模型偶尔会对「设施」输出两条（房间小 + 空调坏），直接计数会让方面分布虚高；
    极性冲突时取更负的一条——投诉比称赞更值得关注。
    """
    seen, order = {}, []
    for a in analysis.aspects:
        if a.aspect not in seen:
            seen[a.aspect] = a
            order.append(a.aspect)
        elif _RANK.get(a.sentiment, 0) > _RANK.get(seen[a.aspect].sentiment, 0):
            seen[a.aspect] = a
    if len(order) != len(analysis.aspects):
        analysis.aspects = [seen[k] for k in order]
    return analysis


# ---------------------------------------------------------------- 单条
def analyze_one(review: Review, *, prompt_version: str = PROMPT_VERSION,
                force_rules: bool = False, cache: dict | None = None) -> ReviewAnalysis:
    engine_hint = "rule" if (force_rules or not llm.is_live()) else llm.model_name()
    key = _key(review, prompt_version, engine_hint)

    if cache is not None and key in cache:
        rec = cache[key]
        if hasattr(cache, "hits"):
            cache.hits += 1
        return _dedupe(ReviewAnalysis(review_id=review.review_id, **rec))
    if hasattr(cache, "misses"):
        cache.misses += 1

    t0 = time.time()
    try:
        raw, engine = detector.detect(review.text, force_rules=force_rules)
        analysis = ReviewAnalysis(
            review_id=review.review_id,
            overall=raw["overall"],
            aspects=[AspectItem(**a) for a in raw["aspects"]],
            model=engine,
            prompt_version=prompt_version,
        )
    except Exception as exc:
        analysis = ReviewAnalysis(
            review_id=review.review_id, overall="neutral", aspects=[],
            model=engine_hint, prompt_version=prompt_version, error=str(exc)[:200],
        )

    if cache is not None and not analysis.error:
        cache[key] = analysis.model_dump(exclude={"review_id"})

    analysis.__dict__["_elapsed_ms"] = int((time.time() - t0) * 1000)
    return _dedupe(analysis)


# ---------------------------------------------------------------- 批量
def analyze_reviews(reviews: Iterable[Review | dict], *,
                    prompt_version: str = PROMPT_VERSION,
                    limit: int | None = None,
                    force_rules: bool = False,
                    use_cache: bool = True,
                    workers: int = 1,
                    verbose: bool = False) -> list[ReviewAnalysis]:
    """
    reviews 可以是 Review 对象，也可以是成员 B 给的 dict。
    limit 用于小样本验证，正式跑批不传。
    workers>1 时并发调用模型（只用于离线跑批，在线演示保持 1，避免额度抖动）。
    """
    rows = [r if isinstance(r, Review) else Review(**r) for r in reviews]
    if limit:
        rows = rows[:limit]

    cache = _load_cache() if use_cache else None
    t0 = time.time()

    def _one(r):
        return analyze_one(r, prompt_version=prompt_version,
                           force_rules=force_rules, cache=cache)

    out = []
    if workers and workers > 1 and len(rows) > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for i, res in enumerate(pool.map(_one, rows), 1):
                out.append(res)
                if verbose and i % 20 == 0:
                    print(f"  {i}/{len(rows)} 用时 {time.time() - t0:.1f}s", flush=True)
        return out

    for i, r in enumerate(rows, 1):
        out.append(_one(r))
        if verbose and i % 20 == 0:
            print(f"  {i}/{len(rows)} 用时 {time.time() - t0:.1f}s", flush=True)
    return out


def to_rows(results: list[ReviewAnalysis]) -> list[dict]:
    """展平成 CSV 行：一条评论的每个方面一行。"""
    rows = []
    for a in results:
        if not a.aspects:
            rows.append({
                "review_id": a.review_id, "aspect": "", "opinion": "",
                "sentiment": "", "evidence": "", "overall": a.overall,
                "model": a.model, "prompt_version": a.prompt_version,
                "error": a.error or "",
            })
            continue
        for item in a.aspects:
            rows.append({
                "review_id": a.review_id, "aspect": item.aspect,
                "opinion": item.opinion, "sentiment": item.sentiment,
                "evidence": item.evidence, "overall": a.overall,
                "model": a.model, "prompt_version": a.prompt_version,
                "error": a.error or "",
            })
    return rows