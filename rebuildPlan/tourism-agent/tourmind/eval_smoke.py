# -*- coding: utf-8 -*-
"""
ABSA 冒烟评测：拿 gold_demo.jsonl 走一遍 预测 → 评估 的完整链路。

    python -m tourmind.eval_smoke

它验证的是"评估脚本能跑、指标算得出来"，不是模型效果 ——
模型效果要等人工标注集（data/annotation_sample_100.csv）填完再看。
"""

import csv
import json
from pathlib import Path

from .absa import analyze_reviews, to_rows
from .absa.absa_evaluation import evaluate, load_texts, report
from .tools import data_access as da

ROOT = Path(__file__).resolve().parent.parent
GOLD = ROOT / "data" / "gold_demo.jsonl"
PRED = ROOT / "cache" / "pred_demo.csv"


def main():
    gold = {}
    with GOLD.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rec = json.loads(line)
                gold[rec["review_id"]] = rec

    rows = [r for r in da.query_reviews(limit=20000) if r["review_id"] in gold]
    results = analyze_reviews(rows, force_rules=False)
    flat = to_rows(results)

    PRED.parent.mkdir(parents=True, exist_ok=True)
    with PRED.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(flat[0].keys()))
        w.writeheader()
        w.writerows(flat)

    print(f"预测 {len(results)} 条 → {PRED}")
    print(report(evaluate({str(k): {"overall": next(r.overall for r in results if r.review_id == k),
                                    "aspects": [{"aspect": a.aspect, "sentiment": a.sentiment,
                                                 "evidence": a.evidence}
                                                for r in results if r.review_id == k
                                                for a in r.aspects]}
                           for k in gold},
                          gold, load_texts(ROOT / "data" / "kunming_reviews.csv"))))


if __name__ == "__main__":
    main()