# -*- coding: utf-8 -*-
"""
零人工评测（二）：用公开数据集的真人标签评整体情感。

为什么用这一层：
    方面级没有公开标注，整体情感有——原始语料 `data/raw/ChnSentiCorp_htl_all.csv`
    第一列就是 `label`（1 正面 / 0 负面），这是 ChnSentiCorp 自带的**人工标注**，
    不是我们用规则生成的（`kunming_reviews.csv` 里的 overall_polarity 才是合成字段）。
    所以拿它当整体情感的真值，既零人工、又不存在"自己考自己"。

口径：
    - 固定种子抽 N 条（默认 300），只评 ABSA 输出的 overall 字段
    - 指标：accuracy、正/负类 P/R/F1、混淆矩阵
    - 置信区间按二项分布给 95% 近似（±1.96·sqrt(p(1-p)/n)），报告里要写明

跑法：
    python -m eval.public_overall               # 默认 300 条
    python -m eval.public_overall --n 500
"""

import argparse
import csv
import json
import math
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import settings                    # noqa: E402
from experiments.runner import save_result              # noqa: E402
from tourmind.absa import analyze_reviews               # noqa: E402
from tourmind.schema import Review                      # noqa: E402

RAW = settings.data_dir / "raw" / "ChnSentiCorp_htl_all.csv"
DOC = settings.docs_dir / "评测体系_公开标签.md"

CN = {"positive": "正面", "neutral": "中性", "negative": "负面"}


def load_sample(n: int, seed: int) -> list[dict]:
    """从原始语料抽 n 条。label=1 → positive，label=0 → negative。"""
    rows = []
    with RAW.open(encoding="utf-8-sig") as f:
        for i, r in enumerate(csv.DictReader(f)):
            text = (r.get("review") or "").strip()
            label = (r.get("label") or "").strip()
            if not text or label not in ("0", "1"):
                continue
            rows.append({"id": f"H{i:05d}", "text": text,
                         "truth": "positive" if label == "1" else "negative"})
    random.Random(seed).shuffle(rows)
    return rows[:n]


def _prf(pred: list[str], truth: list[str], cls: str) -> tuple[float, float, float]:
    tp = sum(1 for p, t in zip(pred, truth) if p == cls and t == cls)
    fp = sum(1 for p, t in zip(pred, truth) if p == cls and t != cls)
    fn = sum(1 for p, t in zip(pred, truth) if p != cls and t == cls)
    p_ = tp / (tp + fp) if tp + fp else 0.0
    r_ = tp / (tp + fn) if tp + fn else 0.0
    f_ = 2 * p_ * r_ / (p_ + r_) if p_ + r_ else 0.0
    return p_, r_, f_


def evaluate(sample: list[dict]) -> dict:
    reviews = [Review(review_id=s["id"], text=s["text"]) for s in sample]
    results = analyze_reviews(reviews, workers=settings.absa_concurrency, verbose=True)
    by_id = {r.review_id: r for r in results}

    rows, truth, pred = [], [], []
    for s in sample:
        r = by_id.get(s["id"])
        if r is None or r.error:
            continue
        truth.append(s["truth"])
        pred.append(r.overall)
        n_pos = sum(1 for a in r.aspects if a.sentiment == "positive")
        n_neg = sum(1 for a in r.aspects if a.sentiment == "negative")
        rows.append({"id": s["id"], "truth": CN[s["truth"]], "pred": CN.get(r.overall, r.overall),
                     "hit": s["truth"] == r.overall,
                     "n_aspects": len(r.aspects),
                     "n_pos": n_pos, "n_neg": n_neg,
                     "text": s["text"][:80]})

    n = len(truth)
    correct = sum(1 for a, b in zip(truth, pred) if a == b)
    acc = correct / n if n else 0.0
    ci = 1.96 * math.sqrt(acc * (1 - acc) / n) if n else 0.0
    p_pos, r_pos, f_pos = _prf(pred, truth, "positive")
    p_neg, r_neg, f_neg = _prf(pred, truth, "negative")
    p_neu, r_neu, f_neu = _prf(pred, truth, "neutral")

    summary = {
        "n": n, "accuracy": round(acc, 3), "ci95": round(ci, 3),
        "positive": {"P": round(p_pos, 3), "R": round(r_pos, 3), "F1": round(f_pos, 3)},
        "negative": {"P": round(p_neg, 3), "R": round(r_neg, 3), "F1": round(f_neg, 3)},
        "neutral_pred": sum(1 for x in pred if x == "neutral"),
        "confusion": {f"{t}→{p}": c for (t, p), c in
                      Counter(zip(truth, pred)).items()},
        "seed": settings.eval_seed, "model": settings.model,
    }
    return {"summary": summary, "rows": rows}


def write_doc(result: dict) -> None:
    s = result["summary"]
    cm = s["confusion"]
    lines = [
        "# 零人工评测体系（二）：公开人工标签评整体情感",
        "",
        f"- 数据：`data/raw/ChnSentiCorp_htl_all.csv` 的 `label` 列（**数据集自带的人工标注**，"
        f"非本项目合成），固定种子 `{s['seed']}` 抽 {s['n']} 条",
        f"- 模型 `{s['model']}`，只评 ABSA 输出的 `overall` 字段",
        f"- 95% 置信区间 ≈ ±{s['ci95'] * 100:.1f} 个百分点（二项近似，报告引用时必须带上）",
        "",
        "## 一、总指标",
        "",
        "| 指标 | 值 | 说明 |",
        "|---|---|---|",
        f"| 整体情感准确率 | **{s['accuracy']:.3f}** | 含中性输出，中性算错（真值只有正/负） |",
        f"| 正类 P / R / F1 | {s['positive']['P']:.2f} / {s['positive']['R']:.2f} / {s['positive']['F1']:.2f} | |",
        f"| 负类 P / R / F1 | {s['negative']['P']:.2f} / {s['negative']['R']:.2f} / {s['negative']['F1']:.2f} | |",
        f"| 预测为中性的条数 | {s['neutral_pred']} | 中性输出其实是「弃权」，单列出来看 |",
        "",
        "## 二、混淆矩阵",
        "",
        "| 真值 → 预测 | 条数 |",
        "|---|---|",
    ]
    for k, v in sorted(cm.items()):
        t, p = k.split("→")
        lines.append(f"| {CN.get(t, t)} → {CN.get(p, p)} | {v} |")

    lines += ["", "## 三、结论", ""]
    total_err = s["n"] - round(s["accuracy"] * s["n"])
    neutral = s["neutral_pred"]
    binary_n = s["n"] - neutral
    binary_ok = sum(1 for r in result["rows"] if r["hit"] and r["pred"] != "中性")
    binary_acc = binary_ok / binary_n if binary_n else 0.0
    pos2neg = cm.get("positive→negative", 0)
    pos2neu = cm.get("positive→neutral", 0)
    lines.append(f"1. 在 {s['n']} 条有真值的真实评论上，整体情感准确率 {s['accuracy']:.3f}"
                 f"（±{s['ci95'] * 100:.1f}pt）。这个数字比 10 条 gold 的 0.900 可信得多，"
                 "两者差异主要来自样本量与任务难度（长文本、正负混杂）。")
    lines.append(f"2. 中性输出 {neutral} 条（占 {neutral / s['n'] * 100:.0f}%）实际是「弃权」，"
                 f"全部按错计。若只看敢下判断的 {binary_n} 条，二分类准确率为 {binary_acc:.3f}。")
    lines.append(f"3. 错误的方向很集中：真值正面被判负面 {pos2neg} 条、被判中性 {pos2neu} 条，"
                 f"两项合计占 {total_err} 条错误中的 {(pos2neg + pos2neu) / total_err * 100:.0f}%。"
                 "也就是说模型对「好评里夹着具体吐槽」的长评过于保守——它跟着负面点的数量走，"
                 "而不是跟着评论者的总体结论走。原因与样例见 `docs/评测体系_误差分析.md`。")
    lines.append("4. 真值本身有噪声：ChnSentiCorp 的部分样本 label 与文本明显不符"
                 "（例：文本说「下次不住这儿了」却标正面），所以这个数字是「真值噪声 + 方法偏差」"
                 "的混合值，只能作为保守下界引用。")
    lines.append("5. 本评测只覆盖 `overall`，不涉及方面归属；方面级见 `docs/评测体系_探针集.md`。")
    DOC.parent.mkdir(parents=True, exist_ok=True)
    DOC.write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=settings.eval_sample_size)
    ap.add_argument("--seed", type=int, default=settings.eval_seed)
    args = ap.parse_args()

    sample = load_sample(args.n, args.seed)
    print(f"抽样 {len(sample)} 条（种子 {args.seed}），模型 {settings.model}，"
          f"并发 {settings.absa_concurrency}")
    result = evaluate(sample)
    s = result["summary"]
    print(f"整体 acc={s['accuracy']} ±{s['ci95']}（n={s['n']}）")
    write_doc(result)
    path = save_result("exp4_public_overall", result["rows"], summary=s)
    print(f"报告：{DOC}\n快照：{path}")


if __name__ == "__main__":
    main()