"""加载训练好的 TextCNN，在测试集上算指标、混淆矩阵、错误样例与低置信度兜底。

用法（必须用 PyTorch 环境）：
    D:\\develop\\agent\\pytorch\\env\\python.exe ml\\evaluate.py
    D:\\develop\\agent\\pytorch\\env\\python.exe ml\\evaluate.py --label sentiment

产物：
    data/processed/ml/metrics.json             页面主数据源（指标 + 混淆矩阵 + 曲线）
    data/processed/ml/predictions_test.jsonl   全量预测，供报告与错误分析
    data/processed/ml/error_samples.json       8 条典型误判，页面直接展示
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone

import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

from common import (
    LABELS,
    MODEL_DIR,
    OUT_DIR,
    confusion_matrix,
    label_distribution,
    per_class_scores,
    read_json,
)
from train_textcnn import TextCNN


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="评估 TextCNN")
    parser.add_argument("--label", choices=["rating", "sentiment"], default="rating")
    parser.add_argument("--batch-size", type=int, default=256)
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.45,
        help="低置信度兜底阈值（实测最优；阈值越高，回退越多，准确率越低）",
    )
    parser.add_argument("--error-samples", type=int, default=8)
    return parser.parse_args()


def build_model(manifest: dict) -> TextCNN:
    cfg = manifest["config"]
    model = TextCNN(
        vocab_size=int(cfg["vocab_size"]),
        embed_dim=int(cfg["embed_dim"]),
        num_classes=int(cfg["num_classes"]),
        kernel_sizes=tuple(cfg["kernel_sizes"]),
        num_filters=int(cfg["num_filters"]),
        dropout=float(cfg["dropout"]),
    )
    state = torch.load(MODEL_DIR / manifest["file"], map_location="cpu", weights_only=True)
    model.load_state_dict(state)
    model.eval()
    return model


def load_test_meta(label: str) -> list[dict]:
    path = OUT_DIR / f"test_meta_{label}.jsonl"
    rows: list[dict] = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def main() -> int:
    args = parse_args()
    label = args.label

    manifest_path = MODEL_DIR / "manifest.json"
    if not manifest_path.exists():
        print("[评估失败] 找不到 models/manifest.json，先运行 train_textcnn.py", file=sys.stderr)
        return 1
    manifest = read_json(manifest_path)
    if manifest.get("label_source") != label:
        # 主模型叫 manifest.json；对照实验的清单放在同名文件旁边
        alt = MODEL_DIR / f"manifest_{label}.json"
        if alt.exists():
            manifest = read_json(alt)
        else:
            print(
                f"[评估失败] manifest 对应 {manifest.get('label_source')}，"
                f"没有找到 {label} 的模型清单",
                file=sys.stderr,
            )
            return 1

    dataset_path = OUT_DIR / f"dataset_{label}.pt"
    if not dataset_path.exists():
        print(f"[评估失败] 缺少 {dataset_path.name}", file=sys.stderr)
        return 1

    data = torch.load(dataset_path, weights_only=True)
    model = build_model(manifest)
    meta = load_test_meta(label)
    test = data["test"]
    if len(meta) != len(test["y"]):
        print(
            f"[评估失败] 测试集张量 {len(test['y'])} 条与原文 {len(meta)} 条不一致，"
            "请重新运行 export_dataset.py",
            file=sys.stderr,
        )
        return 1

    loader = DataLoader(TensorDataset(test["x"], test["y"]), batch_size=args.batch_size)
    criterion = nn.CrossEntropyLoss()

    probs_all: list[list[float]] = []
    preds: list[int] = []
    total_loss = 0.0
    with torch.no_grad():
        for xb, yb in loader:
            logits = model(xb)
            total_loss += criterion(logits, yb).item() * len(yb)
            probs = torch.softmax(logits, dim=1)
            probs_all.extend(probs.tolist())
            preds.extend(probs.argmax(dim=1).tolist())

    y_true = test["y"].tolist()
    mat = confusion_matrix(y_true, preds)
    scores = per_class_scores(mat)
    total = len(y_true)

    # 低置信度兜底：softmax 最大概率低于阈值时，回退到词典分类（test_meta 里的 sentiment 字段）
    def apply_fallback(threshold: float) -> tuple[list[int], int]:
        merged = list(preds)
        swapped = 0
        for i, (prob, row) in enumerate(zip(probs_all, meta)):
            if max(prob) >= threshold:
                continue
            rule = row.get("sentiment")
            if rule in LABELS:
                merged[i] = LABELS.index(rule)
                swapped += 1
        return merged, swapped

    fallback_preds, fallback_count = apply_fallback(args.threshold)
    fallback_scores = per_class_scores(confusion_matrix(y_true, fallback_preds))

    # 阈值扫描：页面画出「回退率 / 准确率」随阈值的变化，说明兜底并非越高越好
    fallback_curve = []
    for step in range(6, 20):  # 0.30 ~ 0.95，步长 0.05
        threshold = round(step * 0.05, 2)
        merged, swapped = apply_fallback(threshold)
        acc = per_class_scores(confusion_matrix(y_true, merged))["accuracy"]
        fallback_curve.append(
            {
                "threshold": threshold,
                "rate": round(swapped / max(total, 1), 4),
                "accuracy": acc,
            }
        )

    # 全量预测落盘，供报告引用
    with open(OUT_DIR / "predictions_test.jsonl", "w", encoding="utf-8") as fh:
        for i, row in enumerate(meta):
            record = {
                "review_id": row.get("review_id"),
                "poi_key": row.get("poi_key"),
                "date": row.get("date"),
                "text": row.get("text"),
                "true": LABELS[y_true[i]],
                "pred": LABELS[preds[i]],
                "prob": round(probs_all[i][preds[i]], 4),
                "correct": bool(preds[i] == y_true[i]),
                "fallback": bool(fallback_count and fallback_preds[i] != preds[i]),
            }
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    # 挑典型误判：优先"置信度高但错"，最能说明模型盲区
    wrong = [
        (i, probs_all[i][preds[i]])
        for i in range(total)
        if preds[i] != y_true[i]
    ]
    wrong.sort(key=lambda item: item[1], reverse=True)
    samples = []
    for i, prob in wrong[: args.error_samples]:
        row = meta[i]
        samples.append(
            {
                "review_id": row.get("review_id"),
                "poi_key": row.get("poi_key"),
                "text": row.get("text"),
                "true": LABELS[y_true[i]],
                "pred": LABELS[preds[i]],
                "prob": round(prob, 4),
                "rule_label": row.get("sentiment"),
                "rating": row.get("rating"),
            }
        )
    with open(OUT_DIR / "error_samples.json", "w", encoding="utf-8") as fh:
        json.dump(samples, fh, ensure_ascii=False, indent=2)

    history_path = OUT_DIR / f"train_history_{label}.json"
    history = read_json(history_path) if history_path.exists() else {}

    stats_path = OUT_DIR / f"dataset_stats_{label}.json"
    stats = read_json(stats_path) if stats_path.exists() else {}

    metrics = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "label_source": label,
        "model": {
            "name": manifest.get("name"),
            "file": manifest.get("file"),
            "sha256": manifest.get("sha256"),
            "framework": manifest.get("framework"),
            "device": manifest.get("device"),
            "param_count": manifest.get("param_count"),
            "vocab_size": manifest.get("vocab_size"),
            "elapsed_sec": manifest.get("elapsed_sec"),
            "config": manifest.get("config"),
            "created_at": manifest.get("created_at"),
        },
        "dataset": {
            "vocab_size": manifest.get("vocab_size"),
            "max_len": (stats.get("max_len") if stats else None),
            "splits": {
                name: len(data[name]["y"]) for name in ("train", "val", "test")
            },
            "label_distribution": {
                name: label_distribution(data[name]["y"].tolist())
                for name in ("train", "val", "test")
            },
            "date_ranges": stats.get("date_ranges", {}),
        },
        "test": {
            "total": total,
            "loss": round(total_loss / max(total, 1), 4),
            "accuracy": scores["accuracy"],
            "macro_f1": scores["macro_f1"],
            "weighted_f1": scores["weighted_f1"],
            "confusion_matrix": mat,
            "per_class": scores["per_class"],
        },
        "fallback": {
            "threshold": args.threshold,
            "count": fallback_count,
            "rate": round(fallback_count / max(total, 1), 4),
            "accuracy_before": scores["accuracy"],
            "accuracy_after": fallback_scores["accuracy"],
            "macro_f1_after": fallback_scores["macro_f1"],
            "curve": fallback_curve,
        },
        "train_history": history,
    }
    with open(OUT_DIR / "metrics.json", "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, ensure_ascii=False, indent=2)

    print("=" * 62)
    print(f"设备/模型     : cpu  |  {manifest.get('file')}")
    print(f"测试集        : {total} 条")
    print(f"accuracy      : {scores['accuracy']:.4f}")
    print(f"macro-F1      : {scores['macro_f1']:.4f}")
    print(f"weighted-F1   : {scores['weighted_f1']:.4f}")
    print("每类指标:")
    for row in scores["per_class"]:
        print(
            f"  {row['label_zh']}  P {row['precision']:.3f}  "
            f"R {row['recall']:.3f}  F1 {row['f1']:.3f}  n={row['support']}"
        )
    print("混淆矩阵（行=真实，列=预测）:")
    for i, line in enumerate(mat):
        print(f"  {LABELS[i]:<9} {line}")
    print(
        f"低置信度兜底  : 阈值 {args.threshold}  回退 {fallback_count} 条 "
        f"({fallback_count / max(total, 1):.2%})  "
        f"acc {scores['accuracy']:.4f} -> {fallback_scores['accuracy']:.4f}"
    )
    print(f"产物          : {OUT_DIR / 'metrics.json'}")
    print("=" * 62)
    print("下一步: attack.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
