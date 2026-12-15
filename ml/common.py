"""深度学习实验的公共工具：路径、标签映射、字符词表、时间切分。

本目录独立于主项目运行环境：
  - 只用 torch / numpy / 标准库，不 import processing，避免 numpy 2.x 冲突；
  - 所有文件读写显式 encoding="utf-8"；
  - 产物一律落到 data/processed/ml/ 与 models/，Flask 只读 JSON。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parent.parent
REVIEWS = ROOT / "data" / "processed" / "reviews_clean.jsonl"
OUT_DIR = ROOT / "data" / "processed" / "ml"
MODEL_DIR = ROOT / "models"

# 标签顺序在所有产物里固定，混淆矩阵行列与之一致
LABELS = ["negative", "neutral", "positive"]
LABEL_ZH = {"negative": "负面", "neutral": "中性", "positive": "正面"}

PAD_TOKEN = "<pad>"
UNK_TOKEN = "<unk>"
PAD_ID = 0
UNK_ID = 1

DEFAULT_VOCAB_SIZE = 5000
DEFAULT_MAX_LEN = 128

# 时间外推切分点：用历史预测未来，同时避免同一 POI 同期评论泄漏
TRAIN_END = "2025-10-01"   # [开始, TRAIN_END) 为训练
VAL_END = "2026-01-01"     # [TRAIN_END, VAL_END) 为验证，之后为测试

_KEEP = re.compile(r"[\u4e00-\u9fffA-Za-z0-9]")


def normalize(text: str) -> str:
    """只保留汉字、字母、数字，去掉标点空白，降低词表规模。"""
    if not text:
        return ""
    return "".join(_KEEP.findall(text))


def rating_to_label(rating: Any) -> str | None:
    """星级映射为三分类。缺失星级返回 None（该样本不参与训练）。"""
    if rating is None:
        return None
    try:
        value = float(rating)
    except (TypeError, ValueError):
        return None
    if value >= 4.0:
        return "positive"
    if value >= 3.0:
        return "neutral"
    return "negative"


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


def read_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def build_vocab(texts: Iterable[str], max_size: int = DEFAULT_VOCAB_SIZE) -> dict[str, Any]:
    """按字频取 Top N 构建字符表。pad=0，unk=1，其余从 2 开始。"""
    freq: dict[str, int] = {}
    for text in texts:
        for ch in normalize(text):
            freq[ch] = freq.get(ch, 0) + 1
    chars = sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))[: max(0, max_size - 2)]
    itos = [PAD_TOKEN, UNK_TOKEN] + [ch for ch, _ in chars]
    stoi = {ch: idx for idx, ch in enumerate(itos)}
    return {"itos": itos, "stoi": stoi, "size": len(itos)}


def encode(text: str, stoi: dict[str, int], max_len: int = DEFAULT_MAX_LEN) -> list[int]:
    chars = normalize(text)[:max_len]
    ids = [stoi.get(ch, UNK_ID) for ch in chars]
    if len(ids) < max_len:
        ids += [PAD_ID] * (max_len - len(ids))
    return ids


def split_rows(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """按 date 做时间外推切分，返回 train / val / test 三个列表。"""
    splits: dict[str, list[dict[str, Any]]] = {"train": [], "val": [], "test": []}
    for row in rows:
        date = (row.get("date") or "")[:10]
        if not date:
            continue
        if date < TRAIN_END:
            splits["train"].append(row)
        elif date < VAL_END:
            splits["val"].append(row)
        else:
            splits["test"].append(row)
    return splits


def load_labelled_rows(
    path: Path = REVIEWS, label_source: str = "rating"
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """读取评论并按指定监督信号打标签。

    label_source="rating"    -> 星级映射（主实验，真实用户行为）
    label_source="sentiment" -> 现有词典情感（对照实验，规则蒸馏）
    """
    rows = read_jsonl(path)
    kept: list[dict[str, Any]] = []
    dropped = 0
    for row in rows:
        if label_source == "rating":
            label = rating_to_label(row.get("rating"))
        else:
            label = row.get("sentiment")
        text = normalize(row.get("text") or "")
        if label not in LABELS or not text:
            dropped += 1
            continue
        item = dict(row)
        item["label"] = label
        item["label_id"] = LABELS.index(label)
        item["norm_text"] = text
        kept.append(item)
    stats = {
        "raw": len(rows),
        "kept": len(kept),
        "dropped": dropped,
        "label_source": label_source,
    }
    return kept, stats


def confusion_matrix(y_true: list[int], y_pred: list[int], k: int = 3) -> list[list[int]]:
    """行 = 真实类别，列 = 预测类别，与 sklearn 的 confusion_matrix 一致。"""
    mat = [[0] * k for _ in range(k)]
    for t, p in zip(y_true, y_pred):
        if 0 <= t < k and 0 <= p < k:
            mat[t][p] += 1
    return mat


def per_class_scores(mat: list[list[int]]) -> dict[str, Any]:
    """从混淆矩阵算 precision / recall / f1，并给出 macro 与 weighted 平均。"""
    k = len(mat)
    rows: list[dict[str, Any]] = []
    for i in range(k):
        tp = mat[i][i]
        support = sum(mat[i])
        predicted = sum(mat[r][i] for r in range(k))
        precision = tp / predicted if predicted else 0.0
        recall = tp / support if support else 0.0
        f1 = (
            2 * precision * recall / (precision + recall)
            if (precision + recall) > 0
            else 0.0
        )
        rows.append(
            {
                "label": LABELS[i],
                "label_zh": LABEL_ZH[LABELS[i]],
                "precision": round(precision, 4),
                "recall": round(recall, 4),
                "f1": round(f1, 4),
                "support": support,
            }
        )
    total = sum(row["support"] for row in rows) or 1
    macro_f1 = sum(row["f1"] for row in rows) / k
    weighted_f1 = sum(row["f1"] * row["support"] for row in rows) / total
    accuracy = sum(mat[i][i] for i in range(k)) / total
    return {
        "per_class": rows,
        "accuracy": round(accuracy, 4),
        "macro_f1": round(macro_f1, 4),
        "weighted_f1": round(weighted_f1, 4),
        "total": total,
    }


def label_distribution(ids: Iterable[int]) -> dict[str, int]:
    counts = {name: 0 for name in LABELS}
    for i in ids:
        counts[LABELS[i]] += 1
    return counts
