"""从零训练字符级 TextCNN 情感三分类模型。

用法（必须用 PyTorch 环境）：
    D:\\develop\\agent\\pytorch\\env\\python.exe ml\\train_textcnn.py
    D:\\develop\\agent\\pytorch\\env\\python.exe ml\\train_textcnn.py --label sentiment

产物：
    models/textcnn.pt / textcnn_sentiment.pt   仅 state_dict（纯张量）
    models/textcnn.sha256 / ..._sentiment.sha256
    models/manifest.json                       模型卡 + 哈希 + 配置
    data/processed/ml/train_history_<label>.json  供页面画训练曲线
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

from common import (
    LABELS,
    MODEL_DIR,
    OUT_DIR,
    confusion_matrix,
    per_class_scores,
    read_json,
    write_json,
)


def model_filename(label: str) -> str:
    return "textcnn.pt" if label == "rating" else f"textcnn_{label}.pt"


class TextCNN(nn.Module):
    """字符级 TextCNN：并行 2/3/4 字卷积 + 全局最大池化。"""

    def __init__(
        self,
        vocab_size: int,
        embed_dim: int = 128,
        num_classes: int = 3,
        kernel_sizes: tuple[int, ...] = (2, 3, 4),
        num_filters: int = 128,
        dropout: float = 0.3,
    ) -> None:
        super().__init__()
        self.config = {
            "vocab_size": vocab_size,
            "embed_dim": embed_dim,
            "num_classes": num_classes,
            "kernel_sizes": list(kernel_sizes),
            "num_filters": num_filters,
            "dropout": dropout,
        }
        self.embedding = nn.Embedding(vocab_size, embed_dim, padding_idx=0)
        self.convs = nn.ModuleList(
            [nn.Conv1d(embed_dim, num_filters, k) for k in kernel_sizes]
        )
        self.dropout = nn.Dropout(dropout)
        self.fc = nn.Linear(num_filters * len(kernel_sizes), num_classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        emb = self.embedding(x).transpose(1, 2)  # B, E, L
        feats = [torch.relu(conv(emb)).amax(dim=2) for conv in self.convs]
        return self.fc(self.dropout(torch.cat(feats, dim=1)))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="训练字符级 TextCNN")
    parser.add_argument("--label", choices=["rating", "sentiment"], default="rating")
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--weight-decay", type=float, default=1e-4)
    parser.add_argument("--patience", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


@torch.no_grad()
def run_eval(
    model: nn.Module,
    loader: DataLoader,
    criterion: nn.Module,
    device: torch.device,
) -> dict:
    model.eval()
    total_loss = 0.0
    y_true: list[int] = []
    y_pred: list[int] = []
    for xb, yb in loader:
        xb = xb.to(device)
        yb = yb.to(device)
        logits = model(xb)
        total_loss += criterion(logits, yb).item() * len(yb)
        pred = logits.argmax(dim=1)
        y_true.extend(yb.cpu().tolist())
        y_pred.extend(pred.cpu().tolist())
    mat = confusion_matrix(y_true, y_pred)
    scores = per_class_scores(mat)
    return {
        "loss": total_loss / max(len(y_true), 1),
        "accuracy": scores["accuracy"],
        "macro_f1": scores["macro_f1"],
    }


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    args = parse_args()
    set_seed(args.seed)

    dataset_path = OUT_DIR / f"dataset_{args.label}.pt"
    vocab_path = OUT_DIR / f"vocab_{args.label}.json"
    if not dataset_path.exists() or not vocab_path.exists():
        print(
            f"[训练失败] 缺少 {dataset_path.name} 或 {vocab_path.name}，"
            f"先运行 export_dataset.py --label {args.label}",
            file=sys.stderr,
        )
        return 1

    data = torch.load(dataset_path, weights_only=True)
    vocab = read_json(vocab_path)
    vocab_size = int(vocab["size"])

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"设备: {device}  |  词表: {vocab_size}  |  标签: {args.label}")

    loaders: dict[str, DataLoader] = {}
    for name in ("train", "val", "test"):
        part = data[name]
        ds = TensorDataset(part["x"], part["y"])
        loaders[name] = DataLoader(
            ds,
            batch_size=args.batch_size,
            shuffle=(name == "train"),
            drop_last=False,
        )

    # 类别不平衡：按逆频率给损失加权，避免模型全押正类
    train_y = data["train"]["y"]
    counts = torch.bincount(train_y, minlength=len(LABELS)).float()
    weights = (counts.sum() / (counts.clamp(min=1) * len(LABELS))).to(device)

    model = TextCNN(vocab_size).to(device)
    param_count = sum(p.numel() for p in model.parameters())
    print(f"参数量: {param_count:,}  |  类别权重: {[round(w, 3) for w in weights.tolist()]}")

    criterion = nn.CrossEntropyLoss(weight=weights)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)

    history: dict = {
        "epochs": [],
        "train_loss": [],
        "train_acc": [],
        "val_loss": [],
        "val_acc": [],
        "val_macro_f1": [],
        "best_epoch": 0,
        "best_val_macro_f1": 0.0,
        "elapsed_sec": 0.0,
    }
    best_state: dict | None = None
    best_f1 = -1.0
    stale = 0
    started = time.time()

    for epoch in range(1, args.epochs + 1):
        model.train()
        running = 0.0
        correct = 0
        seen = 0
        for xb, yb in loaders["train"]:
            xb = xb.to(device)
            yb = yb.to(device)
            optimizer.zero_grad()
            logits = model(xb)
            loss = criterion(logits, yb)
            loss.backward()
            optimizer.step()
            running += loss.item() * len(yb)
            correct += (logits.argmax(dim=1) == yb).sum().item()
            seen += len(yb)

        train_loss = running / max(seen, 1)
        train_acc = correct / max(seen, 1)
        val = run_eval(model, loaders["val"], criterion, device)

        history["epochs"].append(epoch)
        history["train_loss"].append(round(train_loss, 4))
        history["train_acc"].append(round(train_acc, 4))
        history["val_loss"].append(round(val["loss"], 4))
        history["val_acc"].append(round(val["accuracy"], 4))
        history["val_macro_f1"].append(round(val["macro_f1"], 4))

        print(
            f"epoch {epoch:>2}  train_loss {train_loss:.4f}  train_acc {train_acc:.4f}  "
            f"val_loss {val['loss']:.4f}  val_acc {val['accuracy']:.4f}  "
            f"val_macroF1 {val['macro_f1']:.4f}"
        )

        if val["macro_f1"] > best_f1 + 1e-4:
            best_f1 = val["macro_f1"]
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            history["best_epoch"] = epoch
            history["best_val_macro_f1"] = round(best_f1, 4)
            stale = 0
        else:
            stale += 1
            if stale >= args.patience:
                print(f"早停：验证集 macro-F1 连续 {args.patience} 轮未提升")
                break

    history["elapsed_sec"] = round(time.time() - started, 2)
    if best_state is None:
        print("[训练失败] 没有得到可用模型", file=sys.stderr)
        return 1

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    model_path = MODEL_DIR / model_filename(args.label)
    # 只存 state_dict：纯张量，加载时可用 weights_only=True，避免 pickle 反序列化执行任意代码
    torch.save(best_state, model_path)
    digest = sha256_of(model_path)
    (MODEL_DIR / f"{model_path.stem}.sha256").write_text(digest + "\n", encoding="utf-8")

    model.load_state_dict(best_state)
    test = run_eval(model, loaders["test"], criterion, device)

    manifest = {
        "name": f"char-textcnn-{args.label}",
        "file": model_path.name,
        "sha256": digest,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "framework": f"pytorch {torch.__version__}",
        "device": str(device),
        "label_source": args.label,
        "labels": LABELS,
        "config": {
            **model.config,
            "batch_size": args.batch_size,
            "lr": args.lr,
            "weight_decay": args.weight_decay,
            "epochs": args.epochs,
            "patience": args.patience,
            "seed": args.seed,
        },
        "param_count": param_count,
        "vocab_size": vocab_size,
        "train_history": {
            "train": len(data["train"]["x"]),
            "val": len(data["val"]["x"]),
            "test": len(data["test"]["x"]),
        },
        "best_epoch": history["best_epoch"],
        "best_val_macro_f1": history["best_val_macro_f1"],
        "test_metrics": {
            "accuracy": test["accuracy"],
            "macro_f1": test["macro_f1"],
            "loss": round(test["loss"], 4),
        },
        "elapsed_sec": history["elapsed_sec"],
        "safe_load": "torch.load(path, map_location='cpu', weights_only=True)",
    }
    write_json(MODEL_DIR / "manifest.json", manifest)
    write_json(OUT_DIR / f"train_history_{args.label}.json", history)

    print("=" * 62)
    print(f"最佳轮次      : {history['best_epoch']}  (val macro-F1 {best_f1:.4f})")
    print(f"测试集        : acc {test['accuracy']:.4f}  macro-F1 {test['macro_f1']:.4f}")
    print(f"模型文件      : {model_path}")
    print(f"SHA-256       : {digest}")
    print(f"耗时          : {history['elapsed_sec']} 秒")
    print("=" * 62)
    print("下一步: evaluate.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
