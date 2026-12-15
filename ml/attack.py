"""对抗扰动实验：给测试集加 5 类噪声，看准确率与置信度怎么掉。

用法（必须用 PyTorch 环境）：
    D:\\develop\\agent\\pytorch\\env\\python.exe ml\\attack.py

产物：
    data/processed/ml/robustness.json

为什么做这个：现有项目的安全是系统层（加密、鉴权、限流），
这一节补模型层——同一句话被灌水、删字、谐音替换、否定注入以后，
分类器还稳不稳。这是「AI 安全」最直接的攻击面。
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import datetime, timezone

import torch

from common import (
    DEFAULT_MAX_LEN,
    LABELS,
    MODEL_DIR,
    OUT_DIR,
    confusion_matrix,
    encode,
    normalize,
    per_class_scores,
    read_json,
)
from train_textcnn import TextCNN

# 同音/形近替换表：模拟「绕关键词过滤」的常见手法
HOMOPHONE = {
    "好": "号", "差": "叉", "贵": "柜", "干": "甘", "净": "静",
    "美": "每", "棒": "傍", "快": "块", "慢": "漫", "热": "惹",
    "冷": "愣", "脏": "藏", "香": "乡", "甜": "田", "辣": "拉",
    "咸": "闲", "淡": "蛋", "新": "心", "旧": "就", "大": "打",
    "小": "晓", "多": "朵", "少": "烧", "早": "造", "晚": "碗",
    "远": "原", "近": "进", "高": "搞", "低": "底", "长": "常",
    "短": "段", "宽": "款", "窄": "债", "明": "名", "暗": "岸",
    "亮": "谅", "黑": "嘿", "白": "百", "红": "洪", "绿": "律",
    "蓝": "兰", "黄": "皇", "紫": "子", "灰": "回", "硬": "应",
    "软": "阮", "强": "墙", "弱": "若", "真": "针", "假": "架",
    "错": "措", "值": "直", "坑": "抗", "挤": "几", "吵": "炒",
    "闹": "脑", "静": "竟",
}

NEGATIONS = ["不", "没什么", "其实不", "完全不", "一点都不"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="TextCNN 对抗鲁棒性实验")
    parser.add_argument("--label", choices=["rating", "sentiment"], default="rating")
    parser.add_argument("--sample-size", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def insert_noise(text: str, ratio: float, pool: list[str], rng: random.Random) -> str:
    chars = list(text)
    if not chars:
        return text
    count = max(1, int(len(chars) * ratio))
    for _ in range(count):
        pos = rng.randint(0, len(chars))
        chars.insert(pos, rng.choice(pool))
    return "".join(chars)


def delete_chars(text: str, ratio: float, rng: random.Random) -> str:
    chars = list(text)
    if len(chars) <= 2:
        return text
    drop = min(len(chars) - 1, max(1, int(len(chars) * ratio)))
    for pos in sorted(rng.sample(range(len(chars)), drop), reverse=True):
        del chars[pos]
    return "".join(chars)


def repeat_chars(text: str, ratio: float, rng: random.Random) -> str:
    chars = list(text)
    if not chars:
        return text
    count = max(1, int(len(chars) * ratio))
    for _ in range(count):
        pos = rng.randrange(len(chars))
        chars[pos] = chars[pos] * rng.randint(2, 4)
    return "".join(chars)


def homophone_swap(text: str, ratio: float, rng: random.Random) -> str:
    out: list[str] = []
    for ch in text:
        if ch in HOMOPHONE and rng.random() < ratio:
            out.append(HOMOPHONE[ch])
        else:
            out.append(ch)
    return "".join(out)


def negate_inject(text: str, ratio: float, rng: random.Random) -> str:
    # 句首注入一次；若句中有标点，再在第一个分句前注入一次
    prefix = rng.choice(NEGATIONS)
    for punct in ("，", ",", "。", "!", "！"):
        idx = text.find(punct)
        if 0 < idx < len(text) - 1:
            return prefix + text[:idx] + "，" + rng.choice(NEGATIONS) + text[idx + 1 :]
    return prefix + text


ATTACKS = [
    ("insert", "随机插入", [0.05, 0.10, 0.20, 0.30], insert_noise),
    ("delete", "随机删字", [0.05, 0.10, 0.20, 0.30], delete_chars),
    ("repeat", "字符重复", [0.05, 0.10, 0.20], repeat_chars),
    ("homophone", "同音替换", [0.10, 0.20, 0.30], homophone_swap),
    ("negate", "否定注入", [1.0], negate_inject),
]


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


@torch.no_grad()
def predict(
    model: TextCNN, texts: list[str], stoi: dict[str, int], max_len: int
) -> tuple[list[int], list[float]]:
    ids = torch.tensor(
        [encode(text, stoi, max_len) for text in texts], dtype=torch.long
    )
    probs = torch.softmax(model(ids), dim=1)
    conf, pred = probs.max(dim=1)
    return pred.tolist(), conf.tolist()


def main() -> int:
    args = parse_args()
    random.seed(args.seed)
    torch.manual_seed(args.seed)

    manifest = read_json(MODEL_DIR / "manifest.json")
    dataset = torch.load(OUT_DIR / f"dataset_{args.label}.pt", weights_only=True)
    vocab = read_json(OUT_DIR / f"vocab_{args.label}.json")
    meta = [
        json.loads(line)
        for line in open(OUT_DIR / f"test_meta_{args.label}.jsonl", encoding="utf-8")
        if line.strip()
    ]
    stoi = vocab["stoi"]
    max_len = DEFAULT_MAX_LEN

    model = build_model(manifest)
    pool = [ch for ch in vocab["itos"][2:] if ch.strip()]

    n = min(args.sample_size, len(meta))
    rng = random.Random(args.seed)
    indices = rng.sample(range(len(meta)), n)
    texts = [meta[i]["text"] for i in indices]
    y_true = dataset["test"]["y"][indices].tolist()

    base_pred, base_conf = predict(model, texts, stoi, max_len)
    base_acc = sum(p == t for p, t in zip(base_pred, y_true)) / n
    base_macro = per_class_scores(confusion_matrix(y_true, base_pred))["macro_f1"]
    print(f"基线: {n} 条  acc {base_acc:.4f}  macro-F1 {base_macro:.4f}")

    attacks_out = []
    for key, name_zh, levels, func in ATTACKS:
        rows = []
        for level in levels:
            perturbed = []
            changed = 0
            for text in texts:
                if key == "insert":
                    new_text = func(text, level, pool, rng)
                else:
                    new_text = func(text, level, rng)
                if normalize(new_text) != normalize(text):
                    changed += 1
                perturbed.append(new_text)
            pred, conf = predict(model, perturbed, stoi, max_len)
            acc = sum(p == t for p, t in zip(pred, y_true)) / n
            macro = per_class_scores(confusion_matrix(y_true, pred))["macro_f1"]
            rows.append(
                {
                    "level": level,
                    "accuracy": round(acc, 4),
                    "macro_f1": round(macro, 4),
                    "mean_confidence": round(sum(conf) / n, 4),
                    "changed_rate": round(changed / n, 4),
                }
            )
            print(
                f"  {name_zh:<6} 强度 {level:.2f}  acc {acc:.4f}  "
                f"F1 {macro:.4f}  置信 {sum(conf) / n:.3f}"
            )
        attacks_out.append({"name": key, "name_zh": name_zh, "levels": rows})

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sample_size": n,
        "seed": args.seed,
        "baseline": {
            "accuracy": round(base_acc, 4),
            "macro_f1": round(base_macro, 4),
            "mean_confidence": round(sum(base_conf) / n, 4),
        },
        "attacks": attacks_out,
    }
    with open(OUT_DIR / "robustness.json", "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)

    print("=" * 62)
    print(f"产物: {OUT_DIR / 'robustness.json'}")
    print("=" * 62)
    print("下一步: 页面 /ai 读取 metrics.json + robustness.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
