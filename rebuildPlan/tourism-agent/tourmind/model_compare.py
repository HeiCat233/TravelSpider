"""
四模型对比：把同一批 gold 跑出并列指标，直接产出实验一的表 1。

    python -m tourmind.model_compare

前提：各模型的 ABSA 结果已在缓存里（跑过 run_demo / eval_smoke 就会缓存），
否则本脚本会真的去调模型，耗时按模型而定。
"""

import json
from pathlib import Path

from .absa import analyze_reviews
from .absa.absa_evaluation import evaluate, load_texts
from .tools import data_access as da

ROOT = Path(__file__).resolve().parent.parent
GOLD = ROOT / "data" / "gold_demo.jsonl"
MODELS = ["qwen-plus", "deepseek-flash", "qwen3.7-plus"]


def main():
    gold = {}
    for line in GOLD.open(encoding="utf-8"):
        if line.strip():
            rec = json.loads(line)
            gold[rec["review_id"]] = rec

    rows = [r for r in da.query_reviews(limit=20000) if r["review_id"] in gold]
    texts = load_texts(ROOT / "data" / "kunming_reviews.csv")

    print(f"{'模型':<16}{'方面P':>8}{'方面R':>8}{'方面F1':>9}{'情感acc':>9}"
          f"{'证据命中':>10}{'整体acc':>9}")
    print("-" * 70)

    from experiments.runner import save_result
    out_rows = []

    from . import llm          # 延迟导入，避免改全局配置带来的缓存错乱

    def _metrics(results):
        preds = {r.review_id: {"overall": r.overall,
                               "aspects": [{"aspect": a.aspect,
                                            "sentiment": a.sentiment,
                                            "evidence": a.evidence}
                                           for a in r.aspects]}
                 for r in results}
        m = evaluate(preds, gold, texts)
        ae = m["aspect_extraction"]
        return {
            "model": "", "kind": "llm",
            "aspect_P": round(ae["precision"], 3),
            "aspect_R": round(ae["recall"], 3),
            "aspect_F1": round(ae["f1"], 3),
            "sentiment_acc": round(m["aspect_sentiment"]["accuracy"], 3),
            "evidence_hit": round(m["evidence_hit_rate"]["rate"], 3),
            "overall_acc": round(m["overall_sentiment"]["accuracy"], 3),
        }

    # 规则兜底也进表：它代表"完全不花钱"的下限
    rule = _metrics(analyze_reviews(rows, force_rules=True))
    rule["model"], rule["kind"] = "rule-v2", "rule"
    out_rows.append(rule)
    print(f"{'rule-v2':<16}{rule['aspect_P']:>8.3f}{rule['aspect_R']:>8.3f}"
          f"{rule['aspect_F1']:>9.3f}{rule['sentiment_acc']:>9.3f}"
          f"{rule['evidence_hit']:>10.3f}{rule['overall_acc']:>9.3f}")

    for model in MODELS:
        import os
        os.environ["LLM_MODEL"] = model
        llm._client = None
        try:
            results = analyze_reviews(rows, force_rules=False)
        except Exception as exc:
            print(f"{model:<16} 调用失败：{str(exc)[:30]}")
            out_rows.append({"model": model, "kind": "llm", "error": str(exc)[:80]})
            continue
        r = _metrics(results)
        r["model"] = model
        out_rows.append(r)
        print(f"{model:<16}{r['aspect_P']:>8.3f}{r['aspect_R']:>8.3f}"
              f"{r['aspect_F1']:>9.3f}{r['sentiment_acc']:>9.3f}"
              f"{r['evidence_hit']:>10.3f}{r['overall_acc']:>9.3f}")

    path = save_result("exp1_model_compare", out_rows,
                       summary={"n_gold": len(gold), "models": [r["model"] for r in out_rows]})
    print(f"\n快照：{path}")


if __name__ == "__main__":
    main()