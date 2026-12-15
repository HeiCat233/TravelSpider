# -*- coding: utf-8 -*-
"""
生成人工标注模板。

    python data/make_label_template.py            # 默认 100 条
    python data/make_label_template.py 200        # 指定条数

输出 data/annotation_sample_100.csv，列结构：
    comment_id, object_name, text,   aspect_1..3, sentiment_1..3, overall, annotator, note

为什么一条评论给 3 个方面槽位：昆明文旅评论平均 1.7 个方面/条，
3 个槽位能覆盖 95% 以上情况，再多就是浪费标注人力。

分层抽样：按 对象 × 正负 分层，保证负面样本不被正样本淹没（原始语料负面只占 26.7%，
随机抽样会导致负面方面几乎学不到）。
"""

import csv
import random
import sys
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent
SRC = DATA / "kunming_reviews.csv"


def main(n=100):
    rows = list(csv.DictReader(SRC.open(encoding="utf-8-sig")))
    random.seed(20261207)

    # 按 对象 × 极性 分层
    buckets = defaultdict(list)
    for r in rows:
        buckets[(r["object_name"], r["overall_polarity"])].append(r)

    picked, per_bucket = [], max(1, n // len(buckets))
    for key, items in buckets.items():
        random.shuffle(items)
        picked.extend(items[:per_bucket])

    random.shuffle(picked)
    picked = picked[:n]

    out = DATA / f"annotation_sample_{n}.csv"
    cols = ["comment_id", "object_name", "text",
            "aspect_1", "sentiment_1", "aspect_2", "sentiment_2",
            "aspect_3", "sentiment_3", "overall", "annotator", "note"]
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in picked:
            w.writerow({"comment_id": r["comment_id"],
                        "object_name": r["object_name"],
                        "text": r["text"]})
    print(f"已生成 {out}（{len(picked)} 条，来自 {len(buckets)} 个分层）")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 100)