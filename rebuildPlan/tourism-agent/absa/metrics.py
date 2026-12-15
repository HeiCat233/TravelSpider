# -*- coding: utf-8 -*-
"""
ABSA 评估。

四个指标：
  1. 方面抽取     micro Precision / Recall / F1（按评论内方面集合匹配）
  2. 方面情感     在命中方面上的 accuracy
  3. 证据质量     evidence 能在原文命中的比例（无需人工，机器可算）
  4. 整体情感     accuracy（对照公开标签或 gold）

用法：
    python -m absa.metrics --pred cache/pred_demo.csv --gold data/gold_demo.jsonl

注意：这一层只认"预测 CSV + 真值文件"，不碰模型；零人工评测体系见 `eval/`。
"""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


def load_gold(path) -> dict:
    """gold.jsonl 每行：{"review_id": "C00001", "overall": "negative",
                       "aspects": [{"aspect": "设施", "sentiment": "negative"}]}"""
    out = {}
    with Path(path).open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rec = json.loads(line)
                out[str(rec["review_id"])] = rec
    return out


def load_preds(path) -> dict:
    """pred.csv 为 service.to_rows() 的结果。"""
    out = defaultdict(lambda: {"overall": None, "aspects": []})
    with Path(path).open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            rid = str(row["review_id"])
            if out[rid]["overall"] is None:
                out[rid]["overall"] = row.get("overall") or "neutral"
            if row.get("aspect"):
                out[rid]["aspects"].append({
                    "aspect": row["aspect"],
                    "sentiment": row.get("sentiment") or "neutral",
                    "evidence": row.get("evidence") or "",
                })
    return dict(out)


def load_texts(csv_path) -> dict:
    out = {}
    with Path(csv_path).open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            rid = row.get("review_id") or row.get("comment_id")
            if rid:
                out[str(rid)] = row.get("text", "")
    return out


def prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return round(p, 4), round(r, 4), round(f1, 4)


def evaluate(preds: dict, gold: dict, texts: dict | None = None) -> dict:
    # ---- 1. 方面抽取
    tp = fp = fn = 0
    per_aspect = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    for rid, g in gold.items():
        gold_set = {a["aspect"] for a in g.get("aspects", [])}
        pred_set = {a["aspect"] for a in preds.get(rid, {}).get("aspects", [])}
        tp += len(gold_set & pred_set)
        fp += len(pred_set - gold_set)
        fn += len(gold_set - pred_set)
        for a in gold_set & pred_set:
            per_aspect[a]["tp"] += 1
        for a in pred_set - gold_set:
            per_aspect[a]["fp"] += 1
        for a in gold_set - pred_set:
            per_aspect[a]["fn"] += 1
    p, r, f1 = prf(tp, fp, fn)

    # ---- 2. 方面情感（只看抽对的方面）
    hit_total = hit_correct = 0
    senti_conf = defaultdict(Counter)
    for rid, g in gold.items():
        gold_map = {a["aspect"]: a["sentiment"] for a in g.get("aspects", [])}
        pred_map = {a["aspect"]: a["sentiment"] for a in preds.get(rid, {}).get("aspects", [])}
        for aspect, gs in gold_map.items():
            if aspect in pred_map:
                hit_total += 1
                if pred_map[aspect] == gs:
                    hit_correct += 1
                senti_conf[aspect][(gs, pred_map[aspect])] += 1
    senti_acc = round(hit_correct / hit_total, 4) if hit_total else 0.0

    # 每个方面的召回（哪些方面最难抽）
    aspect_detail = {}
    for aspect, c in per_aspect.items():
        ap, ar, af = prf(c["tp"], c["fp"], c["fn"])
        aspect_detail[aspect] = {"precision": ap, "recall": ar, "f1": af,
                                 "support": c["tp"] + c["fn"]}

    # ---- 3. 证据命中率
    ev_hit = ev_total = 0
    if texts:
        for rid, pr in preds.items():
            t = texts.get(rid, "")
            for a in pr.get("aspects", []):
                if a.get("evidence"):
                    ev_total += 1
                    if a["evidence"] in t:
                        ev_hit += 1
    ev_rate = round(ev_hit / ev_total, 4) if ev_total else 0.0

    # ---- 4. 整体情感
    ov_total = ov_correct = 0
    for rid, g in gold.items():
        if g.get("overall") and rid in preds:
            ov_total += 1
            if preds[rid]["overall"] == g["overall"]:
                ov_correct += 1
    ov_acc = round(ov_correct / ov_total, 4) if ov_total else 0.0

    return {
        "n_gold": len(gold),
        "aspect_extraction": {"precision": p, "recall": r, "f1": f1,
                              "tp": tp, "fp": fp, "fn": fn},
        "aspect_sentiment": {"accuracy": senti_acc, "evaluated": hit_total},
        "evidence_hit_rate": {"rate": ev_rate, "checked": ev_total},
        "overall_sentiment": {"accuracy": ov_acc, "evaluated": ov_total},
        "per_aspect": aspect_detail,
    }


def report(metrics: dict) -> str:
    ae = metrics["aspect_extraction"]
    lines = [
        "=" * 56,
        "ABSA 评估结果",
        f"标注样本数：{metrics['n_gold']}",
        "-" * 56,
        f"方面抽取   P={ae['precision']:.3f}  R={ae['recall']:.3f}  F1={ae['f1']:.3f}"
        f"  (TP={ae['tp']} FP={ae['fp']} FN={ae['fn']})",
        f"方面情感   acc={metrics['aspect_sentiment']['accuracy']:.3f}"
        f"  (样本 {metrics['aspect_sentiment']['evaluated']})",
        f"证据命中   {metrics['evidence_hit_rate']['rate']:.3f}"
        f"  (检查 {metrics['evidence_hit_rate']['checked']} 条)",
        f"整体情感   acc={metrics['overall_sentiment']['accuracy']:.3f}"
        f"  (样本 {metrics['overall_sentiment']['evaluated']})",
        "-" * 56,
        "分方面表现（F1 从低到高，优先改这些）：",
    ]
    for aspect, d in sorted(metrics["per_aspect"].items(), key=lambda kv: kv[1]["f1"]):
        lines.append(f"  {aspect:<4} F1={d['f1']:.3f}  P={d['precision']:.3f} "
                     f"R={d['recall']:.3f}  支持数={d['support']}")
    lines.append("=" * 56)
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", required=True)
    ap.add_argument("--gold", required=True)
    ap.add_argument("--data", default="data/kunming_reviews.csv")
    args = ap.parse_args()

    preds = load_preds(args.pred)
    gold = load_gold(args.gold)
    texts = load_texts(args.data) if Path(args.data).exists() else None
    print(report(evaluate(preds, gold, texts)))


if __name__ == "__main__":
    main()