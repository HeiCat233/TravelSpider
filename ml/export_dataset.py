"""把清洗后的评论导出为字符 ID 序列 + 时间切分，供训练脚本直接加载。

用法（必须用 PyTorch 环境）：
    D:\\develop\\agent\\pytorch\\env\\python.exe ml\\export_dataset.py
    D:\\develop\\agent\\pytorch\\env\\python.exe ml\\export_dataset.py --label sentiment

产物：
    data/processed/ml/vocab_<label>.json      字符词表（只在训练集上统计）
    data/processed/ml/dataset_<label>.pt      train/val/test 的输入与标签张量
    data/processed/ml/test_meta_<label>.jsonl 测试集原文，供评估与对抗实验使用
    data/processed/ml/dataset_stats_<label>.json
"""

from __future__ import annotations

import argparse
import json
import sys

import torch

from common import (
    DEFAULT_MAX_LEN,
    DEFAULT_VOCAB_SIZE,
    LABELS,
    OUT_DIR,
    build_vocab,
    encode,
    label_distribution,
    load_labelled_rows,
    split_rows,
    write_json,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="导出字符级情感分类数据集")
    parser.add_argument(
        "--label",
        choices=["rating", "sentiment"],
        default="rating",
        help="rating=星级主标签；sentiment=词典标签对照实验",
    )
    parser.add_argument("--vocab-size", type=int, default=DEFAULT_VOCAB_SIZE)
    parser.add_argument("--max-len", type=int, default=DEFAULT_MAX_LEN)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    source = args.label

    rows, stats = load_labelled_rows(label_source=source)
    if not rows:
        print("[导出失败] 没有可用样本，检查 data/processed/reviews_clean.jsonl", file=sys.stderr)
        return 1

    splits = split_rows(rows)
    for name, part in splits.items():
        if not part:
            print(f"[导出失败] 切分 {name} 为空，检查日期范围", file=sys.stderr)
            return 1

    # 词表只在训练集上统计，避免验证/测试集信息泄漏
    vocab = build_vocab((r["text"] for r in splits["train"]), max_size=args.vocab_size)
    stoi = vocab["stoi"]

    tensors: dict[str, dict[str, torch.Tensor]] = {}
    for name, part in splits.items():
        xs = [encode(r["text"], stoi, args.max_len) for r in part]
        ys = [r["label_id"] for r in part]
        tensors[name] = {
            "x": torch.tensor(xs, dtype=torch.long),
            "y": torch.tensor(ys, dtype=torch.long),
        }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dataset_path = OUT_DIR / f"dataset_{source}.pt"
    torch.save(tensors, dataset_path)
    write_json(
        OUT_DIR / f"vocab_{source}.json",
        {"itos": vocab["itos"], "stoi": stoi, "size": vocab["size"]},
    )

    # 测试集原文落 jsonl，评估与扰动实验都从这里读，保证与训练输入完全同源
    meta_path = OUT_DIR / f"test_meta_{source}.jsonl"
    with open(meta_path, "w", encoding="utf-8") as fh:
        for row in splits["test"]:
            record = {
                "review_id": row.get("review_id"),
                "poi_key": row.get("poi_key"),
                "date": row.get("date"),
                "rating": row.get("rating"),
                "sentiment": row.get("sentiment"),
                "text": row.get("text"),
                "label": row["label"],
            }
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    size_stats = {
        "label_source": source,
        "vocab_size": vocab["size"],
        "max_len": args.max_len,
        "splits": {name: len(part) for name, part in splits.items()},
        "label_distribution": {
            name: label_distribution(r["label_id"] for r in part)
            for name, part in splits.items()
        },
        "date_ranges": {
            name: [
                min((r.get("date") or "") for r in part),
                max((r.get("date") or "") for r in part),
            ]
            for name, part in splits.items()
        },
        "source_stats": stats,
    }
    write_json(OUT_DIR / f"dataset_stats_{source}.json", size_stats)

    print("=" * 62)
    print(f"标签来源      : {source}")
    print(f"原始 / 保留   : {stats['raw']} / {stats['kept']}（丢弃 {stats['dropped']}）")
    print(f"词表大小      : {vocab['size']}（Top {args.vocab_size}）")
    for name in ("train", "val", "test"):
        dist = size_stats["label_distribution"][name]
        print(
            f"{name:<13} : {len(splits[name]):>6} 条  "
            f"负 {dist['negative']:>5} / 中 {dist['neutral']:>5} / 正 {dist['positive']:>5}"
        )
    print(f"数据集        : {dataset_path}")
    print(f"测试集原文    : {meta_path}")
    print("=" * 62)
    print("下一步: train_textcnn.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
