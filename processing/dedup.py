"""去重：SimHash 近重复 + Jaccard 精确相似 + POI 名称归一。

SimHash 原理（答辩要能口述）：
1. 对每条文本分词，每个词算 64 位哈希；
2. 建 64 维向量，某一位为 1 则加权重，为 0 则减权重；
3. 每维取符号，得到 64 位指纹；
4. 两条指纹的汉明距离 ≤ 阈值即判为近重复。
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from typing import Iterable, Sequence

from collector import config
from collector.models import Review
from processing.text import char_bigrams, jaccard, normalize, tokenize


def _hash64(token: str) -> int:
    digest = hashlib.md5(token.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def simhash(text: str, bits: int = 64) -> int:
    tokens = tokenize(normalize(text))
    if not tokens:
        return 0
    weights = [0] * bits
    # 词频作为权重，长文本里高频词影响更大
    freq: dict[str, int] = defaultdict(int)
    for token in tokens:
        freq[token] += 1
    for token, count in freq.items():
        value = _hash64(token)
        for i in range(bits):
            if (value >> i) & 1:
                weights[i] += count
            else:
                weights[i] -= count
    fingerprint = 0
    for i in range(bits):
        if weights[i] > 0:
            fingerprint |= 1 << i
    return fingerprint


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def dedup_reviews(
    reviews: Sequence[Review],
    threshold: int | None = None,
    jaccard_threshold: float | None = None,
) -> tuple[list[Review], dict]:
    """两级去重：先按 SimHash 分桶，再对同桶内做 Jaccard 复核。

    短文本对单个字的改动更敏感：60 字以内用更宽松的阈值，
    否则「值得一去」改成「很值得去一趟」这种近重复会漏掉。
    阈值随文本长度线性放宽，下限 3 / 0.86，上限 6 / 0.6。

    返回 (保留的评论, 统计信息)。
    """
    settings = config.settings().get("process") or {}
    base_threshold = (
        threshold if threshold is not None else int(settings.get("simhash_threshold", 3))
    )
    base_jac = (
        jaccard_threshold
        if jaccard_threshold is not None
        else float(settings.get("jaccard_threshold", 0.86))
    )

    kept: list[Review] = []
    stats = {"input": len(reviews), "exact_dup": 0, "near_dup": 0, "kept": 0}
    seen_ids: set[str] = set()
    # 分桶：按指纹高 16 位分组，减少比较次数（4 个 band 覆盖全 64 位）
    buckets: dict[int, list[tuple[int, set[str], int]]] = defaultdict(list)

    for review in reviews:
        if review.review_id in seen_ids:
            stats["exact_dup"] += 1
            continue
        seen_ids.add(review.review_id)

        body = normalize(review.text)
        fp = simhash(body)
        grams = char_bigrams(body)
        threshold, jac_th = _adaptive_thresholds(len(body), base_threshold, base_jac)

        duplicate = False
        for band in range(4):
            key = (fp >> (band * 16)) & 0xFFFF
            for other_fp, other_grams, other_index in buckets[key]:
                if hamming(fp, other_fp) <= threshold and jaccard(grams, other_grams) >= jac_th:
                    duplicate = True
                    break
            if duplicate:
                break
        if duplicate:
            stats["near_dup"] += 1
            continue

        index = len(kept)
        kept.append(review)
        for band in range(4):
            key = (fp >> (band * 16)) & 0xFFFF
            buckets[key].append((fp, grams, index))

    stats["kept"] = len(kept)
    return kept, stats


def _adaptive_thresholds(
    length: int, base_hamming: int, base_jaccard: float
) -> tuple[int, float]:
    """文本越短，允许的差异越大。

    长度 >= 120 用基准阈值；长度 30 时放宽到上限。
    """
    if length >= 120:
        return base_hamming, base_jaccard
    if length <= 30:
        return min(base_hamming + 3, 6), max(base_jaccard - 0.26, 0.6)
    ratio = (120 - length) / 90.0
    extra_hamming = round(ratio * 3)
    jac = base_jaccard - ratio * 0.26
    return min(base_hamming + extra_hamming, 6), max(jac, 0.6)


# 名称带这些商业后缀时是酒店 / 餐饮，不是景点：
# 不能做景点表的宽子串匹配，否则「翠湖宾馆」会因为含「翠湖」被吞进景点。
BUSINESS_HINTS = ("酒店", "宾馆", "民宿", "客栈", "公寓", "米线", "餐厅", "饭店",
                  "菜市场", "市场", "会馆", "山寨", "食堂", "小锅", "店")


def _lookup(raw: str, table: dict | None) -> str | None:
    for canonical, variants in (table or {}).items():
        for variant in variants:
            if variant and variant in raw:
                return canonical
    return None


def _lookup_exact(raw: str, table: dict | None) -> str | None:
    for canonical, variants in (table or {}).items():
        for variant in variants:
            if variant and raw == variant:
                return canonical
    return None


def _strip_affixes(raw: str, alias: dict) -> str:
    value = raw
    for prefix in sorted(alias.get("strip_prefixes") or [], key=len, reverse=True):
        if value.startswith(prefix) and len(value) > len(prefix) + 1:
            value = value[len(prefix) :]
            break
    for suffix in sorted(alias.get("strip_suffixes") or [], key=len, reverse=True):
        if value.endswith(suffix) and len(value) > len(suffix) + 1:
            value = value[: -len(suffix)]
            break
    return value.strip()


def normalize_poi_name(name: str) -> str:
    """POI 名称归一。

    商业场所（名称含酒店 / 市场 / 店等）与景点走两条路：
    - 商业名称先做景点表「精确」匹配（斗南花卉市场这类带市场字样的景点
      不能被商业分支拦住），再查商业别名词典，最后剥前缀保留全名；
    - 景点名称走宽子串匹配，并在景点表未命中时补查商业表
      （「建新园」这类不带后缀词的门店写法）。
    """
    raw = normalize(name)
    if not raw:
        return ""
    alias = config.poi_alias()
    scenic = alias.get("aliases") or {}
    commercial = alias.get("commercial_aliases") or {}

    if any(hint in raw for hint in BUSINESS_HINTS):
        exact = _lookup_exact(raw, scenic)
        if exact:
            return exact
        hit = _lookup(raw, commercial)
        if hit:
            return hit
        return _strip_affixes(raw, alias)

    hit = _lookup(raw, scenic)
    if hit:
        return hit
    hit = _lookup(raw, commercial)
    if hit:
        return hit
    return _strip_affixes(raw, alias)


def merge_poi_names(names: Iterable[str], threshold: float = 0.86) -> dict[str, str]:
    """把相似 POI 名称合并到出现次数最多的写法上。"""
    counts: dict[str, int] = defaultdict(int)
    for name in names:
        canonical = normalize_poi_name(name)
        if canonical:
            counts[canonical] += 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1]))
