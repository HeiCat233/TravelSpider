# -*- coding: utf-8 -*-
"""
外部效度检查：把任务一的 ABSA 直接跑在小红书文旅笔记上，看它是否还能用。

为什么要做：主数据集是酒店评论，方面体系有 9 类，但「景色」「排队」在酒店语料里
几乎不出现（基线 0 行）。换上非酒店、非评论文体的文本，才能知道哪些能力是
真的、哪些只是被语料喂出来的。

注意：这份数据**没有人工标签**，所以只统计「覆盖率类」指标，不算准确率：
  - 抽取率：能抽出至少 1 个方面的笔记占比
  - 方面覆盖：9 类里实际出现了几类（重点看景色、排队）
  - 证据命中：evidence 是否能在原文逐字找到
  - 极性分布与 overall 分布

产物：results/rednote_absa_latest.json + 终端摘要
"""

import json
import random
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from absa import analyze_reviews                     # noqa: E402
from contracts.review import Review                  # noqa: E402

CSV = ROOT / "data" / "rednote_travel.csv"
OUT = ROOT / "results" / "rednote_absa_latest.json"
SEED = 20261207
KM_OBJECTS = {"石林景区", "滇池·海埂大坝", "翠湖公园", "西山龙门", "云南民族村",
              "世博园", "阳宗海", "宜良九乡", "长水机场片区", "昆明站片区",
              "南屏街片区", "呈贡大学城", "昆明（景点未指明）"}


def read_rows(path: Path) -> list[dict]:
    """读外部子集；表头是 comment_id，这里补成 review_id 统一口径。"""
    import csv
    with path.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["review_id"] = r.get("review_id") or r.get("comment_id") or ""
    return rows


def pick_sample(rows, n_kunming=13, n_other=27):
    """全部昆明相关 + 随机非昆明，保证样本里既有本地又有泛文旅。"""
    km = [r for r in rows if r["object_name"] in KM_OBJECTS]
    other = [r for r in rows if r["object_name"] not in KM_OBJECTS]
    random.seed(SEED)
    random.shuffle(other)
    return km[:n_kunming] + other[:n_other]


def main():
    if not CSV.exists():
        raise SystemExit(f"缺少 {CSV}，先跑 data/build_rednote_subset.py")

    rows = read_rows(CSV)
    sample = pick_sample(rows)
    reviews = [Review(review_id=r["review_id"], object_name=r["object_name"],
                      category="笔记", region=r.get("region", ""),
                      comment_date=r.get("comment_date", ""), text=r["text"])
               for r in sample]

    print(f"样本 {len(reviews)} 条（昆明相关 {sum(1 for r in reviews if r.object_name in KM_OBJECTS)} 条）")
    print("开始调用 ABSA（首次跑会消耗额度，之后走缓存）…")
    results = analyze_reviews(reviews, workers=4, verbose=True)

    aspects = Counter()
    polarity = Counter()
    overall = Counter()
    hit = total = 0
    with_aspect = 0
    errors = []
    for a in results:
        if a.error:
            errors.append({"review_id": a.review_id, "error": a.error})
            continue
        overall[a.overall] += 1
        if a.aspects:
            with_aspect += 1
        for it in a.aspects:
            aspects[it.aspect] += 1
            polarity[it.sentiment] += 1
            total += 1
            if it.evidence and it.evidence in next(r.text for r in reviews
                                                   if r.review_id == a.review_id):
                hit += 1

    ok = len(results) - len(errors)
    summary = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source": "rednote_travel.csv",
        "sample_size": len(results),
        "kunming_related": sum(1 for r in reviews if r.object_name in KM_OBJECTS),
        "errors": len(errors),
        "extract_rate": round(with_aspect / max(ok, 1) * 100, 1),
        "aspects_per_review": round(total / max(ok, 1), 2),
        "aspect_dist": dict(aspects.most_common()),
        "aspect_kinds": len(aspects),
        "has_scenery": aspects.get("景色", 0),
        "has_queue": aspects.get("排队", 0),
        "polarity_dist": dict(polarity),
        "overall_dist": dict(overall),
        "evidence_hit_rate": round(hit / max(total, 1) * 100, 1),
        "error_detail": errors[:5],
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n===== 结果 =====")
    print(f"完成 {ok}/{len(results)} 条，失败 {len(errors)} 条")
    print(f"抽取率（至少 1 个方面）：{summary['extract_rate']}%")
    print(f"平均每条方面数：{summary['aspects_per_review']}")
    print(f"方面种类：{summary['aspect_kinds']} 类 -> {summary['aspect_dist']}")
    print(f"景色出现 {summary['has_scenery']} 次 / 排队出现 {summary['has_queue']} 次")
    print(f"证据命中率：{summary['evidence_hit_rate']}%")
    print(f"极性分布：{summary['polarity_dist']}")
    print(f"整体情感：{summary['overall_dist']}")
    print(f"-> {OUT}")

    print("\n===== 抽样 3 条看细节 =====")
    for a in results[:3]:
        src = next(r for r in reviews if r.review_id == a.review_id)
        print(f"\n[{a.review_id}] {src.object_name} | {src.text[:50]}…")
        print(f"  overall={a.overall}")
        for it in a.aspects[:4]:
            print(f"  - {it.aspect} / {it.sentiment} / {it.evidence[:30]}")


if __name__ == "__main__":
    main()