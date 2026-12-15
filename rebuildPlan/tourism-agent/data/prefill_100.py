# -*- coding: utf-8 -*-
"""
把 annotation_sample_100.csv 先用 qwen-plus 预标一遍，人工只做校对。

    python data/prefill_100.py            # 预标（有缓存会直接命中）
    python data/prefill_100.py --rules    # 不花额度，用规则基线预标（质量差，仅应急）

输出：data/annotation_sample_100.csv（原空白模板备份为 annotation_sample_100_blank.csv）
列约定：aspect_i / sentiment_i（中文 正面/中性/负面）/ overall（中文）

注意：预标 ≠ 标注。答辩时说明这是"人机双标、以人标为准"，
评测数字必须用人工校对后的版本重跑，否则等于自己考自己。
"""

import csv
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tourmind import llm
from tourmind.absa import analyze_reviews
from tourmind.schema import SENT_CN, Review

SRC = ROOT / "data" / "annotation_sample_100.csv"
BLANK = ROOT / "data" / "annotation_sample_100_blank.csv"

FIELDS = ["comment_id", "object_name", "text",
          "aspect_1", "sentiment_1", "aspect_2", "sentiment_2",
          "aspect_3", "sentiment_3", "overall", "annotator", "note"]


def main():
    force_rules = "--rules" in sys.argv
    rows = list(csv.DictReader(SRC.open(encoding="utf-8-sig")))
    print(f"待预标 {len(rows)} 条，引擎：{'规则基线' if force_rules else llm.model_name()}")

    if not BLANK.exists():
        shutil.copyfile(SRC, BLANK)
        print(f"空白模板已备份：{BLANK}")

    reviews = [Review(review_id=r["comment_id"], object_name=r.get("object_name", ""),
                      text=r["text"]) for r in rows]
    t0 = time.time()
    results = analyze_reviews(reviews, force_rules=force_rules, verbose=True)
    by_id = {r.review_id: r for r in results}

    filled = 0
    for r in rows:
        a = by_id.get(r["comment_id"])
        # 中文情感值，供人工直接改
        for i in range(1, 4):
            r[f"aspect_{i}"] = ""
            r[f"sentiment_{i}"] = ""
        if a:
            for i, item in enumerate(a.aspects[:3], 1):
                r[f"aspect_{i}"] = item.aspect
                r[f"sentiment_{i}"] = SENT_CN.get(item.sentiment, item.sentiment)
            r["overall"] = SENT_CN.get(a.overall, a.overall)
            r["annotator"] = "qwen-plus 预标"
            r["note"] = "待人工校对：" + (a.error or "")
            filled += 1 if a.aspects else 0

    with SRC.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})

    u = llm.usage()
    print(f"\n完成 {len(rows)} 条，其中抽出方面的 {filled} 条，"
          f"用时 {time.time() - t0:.0f}s，token {u['total_tokens']}")
    print(f"写回：{SRC}")
    print("下一步：逐行核对 aspect/sentiment，改完把 annotator 改成自己的名字，再跑 eval。")


if __name__ == "__main__":
    main()