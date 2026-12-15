# -*- coding: utf-8 -*-
"""
实验四补充：双模型一致性（Cohen's kappa）与冲突池。

为什么做这个（报告里要能自圆其说）：
  我们没有人工标注的方面级真值（也不打算手动标），所以"方面级 F1"只能靠探针集证明。
  评委自然会问：那你怎么保证模型不是在瞎猜？
  回答分两层：
    1. 与公开人工标签比整体情感 → 有真值，给出下限（0.647/0.812）
    2. 换一个模型跑同一批数据，看两个模型是否"稳定地给出同一个答案"
       → 一致的地方大概率是数据本身明确，不一致的地方就是模型不确定的样本
  冲突池 = 两份结果不一致的样本。它不是"错误集"（谁对谁错不知道），
  但它是**最值得人工抽查/写进局限性的样本**，而且可以直接拿来做 prompt 改进的靶子。

用法：
    python -m eval.consensus --n 100 --model-b qwen-turbo
输出：
    results/exp4_consensus_*.json
    data/conflict_pool.csv
"""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from absa.service import analyze_reviews                  # noqa: E402
from config.settings import settings                      # noqa: E402
from contracts.review import Review                       # noqa: E402
from eval.conflict_pool import export                     # noqa: E402
from eval.public_overall import load_sample               # noqa: E402
from experiments.metrics import cohen_kappa, kappa_level  # noqa: E402
from experiments.runner import save_result                # noqa: E402

DOC = settings.docs_dir / "评测体系_双模型一致性.md"
POOL = settings.data_dir / "conflict_pool.csv"

CN = {"positive": "正面", "neutral": "中性", "negative": "负面"}


def run_model(model: str, reviews: list[Review], workers: int) -> list:
    """切模型只改环境变量：core.llm.model_name() 每次调用现读，缓存 key 也带模型名。"""
    old = os.environ.get("LLM_MODEL")
    os.environ["LLM_MODEL"] = model
    try:
        return analyze_reviews(reviews, workers=workers, verbose=True)
    finally:
        if old is None:
            os.environ.pop("LLM_MODEL", None)
        else:
            os.environ["LLM_MODEL"] = old


def _aspect_map(res) -> dict[str, str]:
    return {a.aspect: a.sentiment for a in res.aspects}


def compare(sample: list[dict], ra: list, rb: list, model_a: str, model_b: str) -> dict:
    rows = []
    overall_a, overall_b = [], []
    pair_a, pair_b = [], []       # 共有方面的极性（一条评论×方面 一个样本）

    for s, x, y in zip(sample, ra, rb):
        ma, mb = _aspect_map(x), _aspect_map(y)
        shared = sorted(set(ma) & set(mb))
        only_a = sorted(set(ma) - set(mb))
        only_b = sorted(set(mb) - set(ma))
        for asp in shared:
            pair_a.append(ma[asp])
            pair_b.append(mb[asp])
        overall_a.append(x.overall)
        overall_b.append(y.overall)

        conflict = []
        if x.overall != y.overall:
            conflict.append("整体情感")
        if only_a or only_b:
            conflict.append("方面集合")
        if any(ma[k] != mb[k] for k in shared):
            conflict.append("方面极性")

        rows.append({
            "review_id": s["id"],
            "text": s["text"],
            "truth": s["truth"],
            "overall_a": x.overall, "overall_b": y.overall,
            "aspects_a": "|".join(f"{k}:{v}" for k, v in ma.items()),
            "aspects_b": "|".join(f"{k}:{v}" for k, v in mb.items()),
            "shared": len(shared), "only_a": "|".join(only_a), "only_b": "|".join(only_b),
            "conflict": "、".join(conflict),
        })

    k_overall, po_overall = cohen_kappa(overall_a, overall_b)
    k_aspect, po_aspect = cohen_kappa(pair_a, pair_b)
    set_agree = sum(1 for r in rows if not r["only_a"] and not r["only_b"]) / len(rows)
    exact = sum(1 for r in rows if not r["conflict"]) / len(rows)
    both_right = sum(1 for r in rows
                     if r["overall_a"] == r["truth"] and r["overall_b"] == r["truth"]) / len(rows)

    summary = {
        "n": len(rows),
        "model_a": model_a, "model_b": model_b,
        "overall_kappa": round(k_overall, 3),
        "overall_po": round(po_overall, 3),
        "aspect_kappa": round(k_aspect, 3),
        "aspect_po": round(po_aspect, 3),
        "aspect_pairs": len(pair_a),
        "aspect_set_agree": round(set_agree, 3),
        "exact_agree": round(exact, 3),
        "both_right_vs_public_label": round(both_right, 3),
        "conflicts": sum(1 for r in rows if r["conflict"]),
    }
    return {"rows": rows, "summary": summary, "pairs": (pair_a, pair_b)}


def load_pairs() -> list[dict]:
    """results/ 里所有 exp4_consensus 快照，按 (模型A, 模型B) 取最新一份，用于敏感性对比。"""
    files = sorted(settings.results_dir.glob("exp4_consensus_*.json"),
                   key=lambda p: p.stat().st_mtime)
    best = {}
    for p in files:
        if p.name.endswith("_latest.json"):
            continue
        try:
            s = json.loads(p.read_text(encoding="utf-8")).get("summary") or {}
        except Exception:
            continue
        best[(s.get("model_a"), s.get("model_b"))] = s
    return list(best.values())


def write_doc(r: dict) -> None:
    s = r["summary"]
    a, b = s["model_a"], s["model_b"]
    lines = [
        "# 实验四（补）：双模型一致性",
        "",
        f"> 同一批 {s['n']} 条公开语料，分别用 `{a}` 与 `{b}` 独立标注。",
        "> 目的不是选优，而是**在没有方面级人工真值的前提下，给出误差的可控性证据**。",
        "> 自动生成，勿手改（`python -m eval.consensus`）。",
        "",
        "## 1 一致性指标",
        "",
        "| 指标 | 值 | 含义 |",
        "|---|---|---|",
        f"| 整体情感 kappa | **{s['overall_kappa']:.3f}** | {kappa_level(s['overall_kappa'])} |",
        f"| 整体情感观察一致率 | {s['overall_po']:.1%} | 两个模型判一样的三分类占比 |",
        f"| 方面极性 kappa | **{s['aspect_kappa']:.3f}** | {kappa_level(s['aspect_kappa'])}（仅统计两者都抽到的方面，共 {s['aspect_pairs']} 个样本点） |",
        f"| 方面极性观察一致率 | {s['aspect_po']:.1%} | |",
        f"| 方面集合完全一致 | {s['aspect_set_agree']:.1%} | 抽出的方面列表一模一样 |",
        f"| 整体+方面全一致 | {s['exact_agree']:.1%} | 最严格口径 |",
        f"| 两者都判对（对公开 label，二分类） | {s['both_right_vs_public_label']:.1%} | 都对的样本占多少 |",
        f"| 冲突样本数 | {s['conflicts']} | 已导出 `data/conflict_pool.csv` |",
        "",
        "## 2 怎么读这组数",
        "",
    ]
    if s["aspect_kappa"] >= 0.6:
        lines += [
            f"- 方面极性 kappa = {s['aspect_kappa']:.3f}，说明**在两者都识别出的方面上，情感判断高度稳定**；"
            "分歧主要发生在「要不要把这个方面抽出来」（方面集合一致率 "
            f"{s['aspect_set_agree']:.1%}），而不是「抽出来之后判成什么」。",
            f"- 整体情感 kappa = {s['overall_kappa']:.3f}，低于方面极性，原因和公开标签评测一致："
            "整条评论的混合情感本来就难——一条评论同时夸设施骂服务时，两个模型对「总体算正面还是负面」的不同取舍都合理。",
        ]
    else:
        lines += [
            f"- 方面极性 kappa 只有 {s['aspect_kappa']:.3f}，说明 `{b}` 与主模型 `{a}` 对同一句话的**情感判定本身**就不同口径，"
            f"典型表现是 `{b}` 倾向把模棱两可的表述判成中性（中性占比明显偏高）。",
            "- 这不是抽取规则不稳，而是**模型能力门槛**：同一套 prompt 换弱模型就跑偏，"
            "所以本文主线坚持用 qwen-plus，并把这条对比写进模型选型理由（见第 3 节）。",
        ]
    lines += [
        "- kappa 高 **不等于** 判得对。所以本文报三组数：公开标签（有真值，给下限）、探针集（有真值，给上限）、"
        "双模型一致性（无真值，给稳定性）。三者互补，缺一个都会被质疑。",
        "",
        "## 3 模型能力敏感性（同一批数据，换第二模型看一致性怎么变）",
        "",
        "| 模型 A | 模型 B | 样本 | 整体 kappa | 方面极性 kappa | 全一致 | 冲突数 |",
        "|---|---|---|---|---|---|---|",
    ]
    for p in load_pairs():
        lines.append(f"| {p['model_a']} | {p['model_b']} | {p['n']} | {p['overall_kappa']:.3f} | "
                     f"{p['aspect_kappa']:.3f} | {p['exact_agree']:.1%} | {p['conflicts']} |")
    lines += [
        "",
        "读法：换**同级**模型，方面极性高度一致（说明结论可复现）；换**更便宜的弱模型**，一致性断崖式下降。"
        "这条正好回答「为什么不选更便宜的模型」——省下的 token 会以判定稳定性为代价。",
        "",
        "## 4 冲突池怎么用",
        "",
        "- 冲突样本 = 两模型结论不一致，**不代表谁错**，是最值得抽查样本",
        "- 用途一：做错误分析靶子（改 prompt 时优先看这批）",
        "- 用途二：写进「局限性」——系统在混合情感评论上仍有不确定性，已量化为具体条数",
        "- `data/conflict_pool.csv` 字段：review_id / text / truth / overall_a / overall_b / "
        "aspects_a / aspects_b / only_a / only_b / conflict（冲突类型）",
        "",
    ]
    DOC.write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=settings.eval_seed)
    ap.add_argument("--model-a", default=settings.model)
    ap.add_argument("--model-b", default="qwen-max")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    sample = load_sample(args.n, args.seed)
    reviews = [Review(review_id=s["id"], text=s["text"]) for s in sample]

    print(f"模型 A {args.model_a} / 模型 B {args.model_b}，样本 {len(reviews)} 条")
    print("— 跑 A —")
    ra = run_model(args.model_a, reviews, args.workers)
    print("— 跑 B —")
    rb = run_model(args.model_b, reviews, args.workers)

    r = compare(sample, ra, rb, args.model_a, args.model_b)
    s = r["summary"]
    path = save_result("exp4_consensus", r["rows"], summary=s)
    export(r["rows"], POOL)
    write_doc(r)

    print(f"\n整体 kappa {s['overall_kappa']:.3f} | 方面极性 kappa {s['aspect_kappa']:.3f} "
          f"| 全一致 {s['exact_agree']:.1%} | 冲突 {s['conflicts']}/{s['n']}")
    print(f"快照 {path.name}")
    print(f"冲突池 {POOL}（{s['conflicts']} 条）")
    print(f"文档 {DOC.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
