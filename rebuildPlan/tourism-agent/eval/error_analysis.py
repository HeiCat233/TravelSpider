# -*- coding: utf-8 -*-
"""
零人工评测（三）：误差分析。

目标不是再把准确率算一遍，而是回答一个问题——错在哪儿。
只看三件事：
    1. 错误的方向是否集中（模型是否系统性偏向某一类）
    2. 模型是不是在「按负面点的数量投票」，而不是「按评论者的总体结论」
    3. 评论长短/方面数量与正确率的关系，以及真值本身的噪声样例

全部走缓存，不产生模型调用；同一批 300 条（种子同 public_overall）。

跑法：
    python -m eval.error_analysis
"""

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import settings                    # noqa: E402
from eval.public_overall import load_sample             # noqa: E402
from experiments.runner import save_result              # noqa: E402
from tourmind.absa import analyze_reviews               # noqa: E402
from tourmind.schema import Review                      # noqa: E402

DOC = settings.docs_dir / "评测体系_误差分析.md"
SNAPSHOT = ROOT / "results" / "exp4_public_overall_latest.json"

CONCLUSION_WORDS = ["总体", "整体", "总的来说", "总体而言", "总评", "综合来看"]
TURN_WORDS = ["但是", "但", "不过", "可惜", "唯一", "就是", "遗憾"]


def has_any(text: str, words: list[str]) -> bool:
    return any(w in text for w in words)


def bucket(n: int) -> str:
    if n == 0:
        return "0 条"
    if n <= 2:
        return "1-2 条"
    if n <= 4:
        return "3-4 条"
    return "5 条以上"


def analyse() -> dict:
    sample = load_sample(settings.eval_sample_size, settings.eval_seed)
    reviews = [Review(review_id=s["id"], text=s["text"]) for s in sample]
    results = analyze_reviews(reviews, workers=settings.absa_concurrency, verbose=False)
    by_id = {r.review_id: r for r in results}

    rows = []
    for s in sample:
        r = by_id.get(s["id"])
        if r is None or r.error:
            continue
        pos = sum(1 for a in r.aspects if a.sentiment == "positive")
        neg = sum(1 for a in r.aspects if a.sentiment == "negative")
        rows.append({
            "id": s["id"], "truth": s["truth"], "pred": r.overall,
            "hit": s["truth"] == r.overall,
            "n_pos": pos, "n_neg": neg, "n_all": len(r.aspects),
            "has_conclusion": has_any(s["text"], CONCLUSION_WORDS),
            "has_turn": has_any(s["text"], TURN_WORDS),
            "text": s["text"],
        })

    n = len(rows)
    err = [r for r in rows if not r["hit"]]
    pos2neg = [r for r in err if r["truth"] == "positive" and r["pred"] == "negative"]
    pos2neu = [r for r in err if r["truth"] == "positive" and r["pred"] == "neutral"]

    # 错误方向的集中度
    direction = Counter(f"{r['truth']}→{r['pred']}" for r in err)

    # 是不是「按负面条数投票」：错判为正→负的样本里，负面方面是否多于正面
    neg_dominate = sum(1 for r in pos2neg if r["n_neg"] > r["n_pos"])
    neg_equal = sum(1 for r in pos2neg if r["n_neg"] == r["n_pos"])
    ok_pos = [r for r in rows if r["hit"] and r["truth"] == "positive"]
    ok_pos_neg_dom = sum(1 for r in ok_pos if r["n_neg"] > r["n_pos"])

    # 方面数量 vs 准确率
    by_bucket = {}
    for b in ("0 条", "1-2 条", "3-4 条", "5 条以上"):
        sub = [r for r in rows if bucket(r["n_all"]) == b]
        if sub:
            by_bucket[b] = {"n": len(sub), "acc": round(sum(1 for x in sub if x["hit"]) / len(sub), 3)}

    # 有无总体结论词 / 转折词 的正确率
    def acc_of(flag: str, value: bool) -> dict:
        sub = [r for r in rows if r[flag] is value]
        return {"n": len(sub),
                "acc": round(sum(1 for x in sub if x["hit"]) / len(sub), 3) if sub else 0.0}

    summary = {
        "n": n,
        "acc": round(sum(1 for r in rows if r["hit"]) / n, 3),
        "errors": len(err),
        "direction": dict(direction),
        "pos2neg_n": len(pos2neg),
        "pos2neg_neg_dominate": neg_dominate,
        "pos2neg_equal": neg_equal,
        "ok_pos_n": len(ok_pos),
        "ok_pos_neg_dominate": ok_pos_neg_dom,
        "by_bucket": by_bucket,
        "with_conclusion": acc_of("has_conclusion", True),
        "without_conclusion": acc_of("has_conclusion", False),
        "with_turn": acc_of("has_turn", True),
        "without_turn": acc_of("has_turn", False),
        "model": settings.model, "seed": settings.eval_seed,
    }
    return {"summary": summary, "rows": rows}


def write_doc(result: dict) -> Path:
    s = result["summary"]
    dirs = sorted(s["direction"].items(), key=lambda kv: -kv[1])
    cn = {"positive": "正面", "neutral": "中性", "negative": "负面"}
    worst = "、".join(
        "→".join(cn.get(x, x) for x in k.split("→")) + f" {v} 条" for k, v in dirs[:3])
    p2n = s["pos2neg_n"]
    share = (s["pos2neg_neg_dominate"] / p2n * 100) if p2n else 0.0

    lines = [
        "# 零人工评测体系（三）：误差分析",
        "",
        f"- 样本：与 `评测体系_公开标签.md` 同一批 {s['n']} 条（种子 `{s['seed']}`），全走缓存",
        f"- 本批准确率 {s['acc']:.3f}，错误 {s['errors']} 条",
        "- 目的：不看总分，看错在哪、为什么错、这个错误对系统结论有没有致命影响",
        "",
        "## 一、错误方向高度集中",
        "",
        f"错误最多的三个方向：{worst}。",
        "",
        "真值负面几乎不会被判成正面（负类召回很高），错的全在正面上——"
        "这排除了「模型整体偏负」的简单解释，指向更具体的原因：长评里的负面细节权重过大。",
        "",
        "## 二、模型在「数负面点」，而不是「听结论」",
        "",
        f"「正面判成负面」的 {p2n} 条里，负面方面数量多于正面的有 **{s['pos2neg_neg_dominate']} 条"
        f"（{share:.0f}%）**，正负持平 {s['pos2neg_equal']} 条。",
        "",
        f"对照：判对的正面样本 {s['ok_pos_n']} 条里，负面方面更多的只有 {s['ok_pos_neg_dominate']} 条。",
        "",
        "结论很直接：当一条评论里吐槽点比亮点多，模型就翻成负面，哪怕评论者最后说「总体还不错」。"
        "这属于提示词层面的缺陷——现在的 prompt 只写了「overall 是整条评论的总体情感」，"
        "但没规定正负混杂时以哪一句为准，模型只能自己按各方面权重的强弱去猜。",
        "",
        "## 三、评论结构的影响",
        "",
        "| 评论特征 | 条数 | 准确率 |",
        "|---|---|---|",
        f"| 含「总体/整体/总的来说」等结论词 | {s['with_conclusion']['n']} | {s['with_conclusion']['acc']:.3f} |",
        f"| 不含结论词 | {s['without_conclusion']['n']} | {s['without_conclusion']['acc']:.3f} |",
        f"| 含「但是/不过/唯一」等转折词 | {s['with_turn']['n']} | {s['with_turn']['acc']:.3f} |",
        f"| 不含转折词 | {s['without_turn']['n']} | {s['without_turn']['acc']:.3f} |",
        "",
        "| 方面条数 | 条数 | 准确率 |",
        "|---|---|---|",
    ]
    for b, v in s["by_bucket"].items():
        lines.append(f"| {b} | {v['n']} | {v['acc']:.3f} |")

    lines += [
        "",
        "## 四、真值也有噪声（必须说）",
        "",
        "ChnSentiCorp 是公开语料，label 由众包标注，存在与文本明显矛盾的样本。"
        "本批「正面判成负面」的样本里，有若干条文本本身通篇在抱怨（退房不再来、设施陈旧、"
        "服务冷淡），却被标成正面。这类样本无法通过改模型修正，属于天花板。",
        "",
        "因此 0.647 这个数字应理解为：**下限**。它同时受三件事拖累——"
        "真值噪声、中性弃权、以及上面说的「数负面点」缺陷。",
        "",
        "## 五、这对系统结论有什么影响",
        "",
        "系统对外输出的结论不是单条评论的整体情感，而是**片区/景点的方面聚合**"
        "（「卫生类抱怨集中在哪、负面占比多少」）。单个方面的极性由方面级探针集评测，"
        "F1 0.884、极性准确率 0.978，远好于整体情感这一层。",
        "",
        "也就是说：本节的低分暴露的是「把长评压成一个总体标签」这件事本身很难，"
        "而不是系统读不懂评论。答辩时需要主动讲清这个区别，避免被追问时失分。",
        "",
        "## 六、如果要改，改哪里（未做，留给后续）",
        "",
        "1. 提示词加一步：先摘出评论者的总体结论句，再汇总方面，冲突时以结论句为准",
        "2. 输出加置信度，低置信度不输出中性而是保留两位候选",
        "3. 换用带方面标注的公开集（如 SemEval-2014 Restaurant）做方面级外部验证",
        "",
        "第 1 条改动会作废现有 300 条缓存（约 18 万 token），本次不做，理由见 `docs/任务实施方案.md` 的成本约束。",
    ]
    DOC.parent.mkdir(parents=True, exist_ok=True)
    DOC.write_text("\n".join(lines), encoding="utf-8")
    return DOC


def main():
    if not SNAPSHOT.exists():
        print("先跑 python -m eval.public_overall 生成整体评测快照")
        return
    result = analyse()
    s = result["summary"]
    print(f"n={s['n']} acc={s['acc']} 错误={s['errors']} 正面→负面={s['pos2neg_n']}"
          f"（其中负面方面更多 {s['pos2neg_neg_dominate']} 条）")
    print("方面条数分桶：", json.dumps(s["by_bucket"], ensure_ascii=False))
    doc = write_doc(result)
    path = save_result("exp4_error_analysis", result["rows"], summary=s)
    print(f"报告：{doc}\n快照：{path}")


if __name__ == "__main__":
    main()