# -*- coding: utf-8 -*-
"""
构造式探针集：零人工的方面级评测。

为什么要它：
    方面级没有公开的人工标注集。让人去标 200 条不现实（一周内做不完），
    让模型标完再当金标又是"自己考自己"。
    所以换成"构造"——评论是我们按模板拼出来的，拼的时候就知道该抽出哪个方面、
    什么极性，标签来自构造过程，不来自我们自己的词表，因此不存在循环论证。

局限（必须写进报告）：
    探针句比真实评论干净，指标偏乐观。它测的是"能力覆盖"，
    真实语料上的表现要靠定性检查和双模型一致性来补。

跑法：
    python -m eval.probe_set --gen          # 只生成 probes_v1.jsonl
    python -m eval.probe_set                # 生成 + 评测（会调用模型，走缓存不重复花钱）
"""

import argparse
import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import settings                       # noqa: E402
from experiments.runner import save_result                 # noqa: E402
from tourmind.absa import analyze_reviews                  # noqa: E402
from tourmind.schema import Review, SENT_CN                # noqa: E402

PROBE_FILE = Path(__file__).resolve().parent / "probes_v1.jsonl"
DOC = settings.docs_dir / "评测体系_探针集.md"

# ---------------------------------------------------------------- 语料库
# 每个方面：正面 / 负面 / 中性各若干句。句子写法刻意贴近真实点评口语，
# 不直接抄规则词表（词表在 tourmind/absa/sentiment.py）。
PHRASES = {
    "景色": {
        "positive": ["窗外能看到滇池，日出很好看", "从阳台望出去就是山，视野开阔"],
        "negative": ["窗外正对马路和工地，没什么可看的", "所谓湖景房其实是看停车场"],
        "neutral": ["窗外是普通街景"],
    },
    "环境": {
        "positive": ["房间很安静，隔音做得不错", "楼道和院子都收拾得清爽"],
        "negative": ["隔壁说话听得一清二楚，整晚没睡好", "楼下就是酒吧，吵到凌晨"],
        "neutral": ["周边是居民区，晚上八点后没什么人"],
    },
    "价格": {
        "positive": ["这个价位很划算，性价比高", "两百出头住成这样，值"],
        "negative": ["一晚六百多，明显偏贵", "加床还要另收钱，感觉被宰"],
        "neutral": ["房价大概三百出头一晚"],
    },
    "交通": {
        "positive": ["离地铁站走路五分钟，很方便", "出门就是公交站，去市区很顺"],
        "negative": ["位置太偏，打车半小时都打不到", "导航都找不到，绕了两圈"],
        "neutral": ["在环城南路附近，坐车十分钟到"],
    },
    "服务": {
        "positive": ["前台很热情，还帮我们提前办了入住", "行李员主动帮拿箱子，态度好"],
        "negative": ["前台爱答不理，问三句答一句", "退房时多收了钱，解释也不给"],
        "neutral": ["办入住用了十来分钟"],
    },
    "卫生": {
        "positive": ["床单很干净，浴室没有异味", "卫生间擦得发亮，毛巾是新的"],
        "negative": ["毛巾上有污渍，卫生间一股味道", "地毯上有头发，杯子有水垢"],
        "neutral": ["每天有人来打扫一次"],
    },
    "排队": {
        "positive": ["办理入住几乎没排队", "退房刷一下就走了，很快"],
        "negative": ["办入住排了四十分钟", "前台只有一个人，队伍排到门口"],
        "neutral": ["前台有三四个人在等"],
    },
    "设施": {
        "positive": ["空调热水都好用，网络也快", "房间设备很新，插座够用"],
        "negative": ["空调不制冷，热水半天不来", "淋浴头堵了，电梯还老坏"],
        "neutral": ["房间配了空调和电视"],
    },
    "餐饮": {
        "positive": ["早餐种类多，米线很好吃", "餐厅的汽锅鸡味道正"],
        "negative": ["早餐很凑合，粥是凉的", "餐厅上菜慢，菜也偏咸"],
        "neutral": ["含早餐，七点开餐"],
    },
}

# 否定式探针：句子里没有正面词，靠否定表达正面意思
NEGATIONS = [
    ("环境", "房间一点都不吵，睡得挺踏实"),
    ("卫生", "毛巾不脏，卫生间也没有怪味"),
    ("价格", "这个价格不算贵"),
    ("交通", "离地铁不算远，走过去十分钟"),
    ("设施", "设施不算旧，空调热水都能用"),
    ("服务", "前台态度不冷淡，问什么都答"),
    ("餐饮", "早餐不算差，米线还热乎"),
    ("景色", "窗外景色不差，能看到山"),
]

# 无方面探针：只讲事实，不应抽出任何方面。
# strict = 纯事实（时间/人数/动机），任何方面都不该抽；
# borderline = 字面上沾到服务/交通，模型抽出来也算"可解释"，单列不扣分。
NONE_PROBES = [
    ("下午三点到店，第二天一早就退房走了。", "strict"),
    ("我们一共三个人，订了两间房。", "borderline"),
    ("这次是出差路过，住了两晚。", "strict"),
    ("朋友推荐的这家，说是在附近上班常来。", "strict"),
    ("入住的时候带了身份证登记。", "borderline"),
    ("房间在六楼，电梯上去两分钟。", "borderline"),
    ("提前一周在网上订的，到店直接办手续。", "borderline"),
    ("这次是第二次来昆明，顺路住一晚。", "strict"),
]

PREFIX = ["", "住了两晚，", "这次出差，", "带家人来的，", "到得比较晚，"]


def _text(body: str, rng: random.Random) -> str:
    pre = rng.choice(PREFIX)
    return f"{pre}{body}。"


def build(n: int = 200, seed: int = 20261207) -> list[dict]:
    rng = random.Random(seed)
    probes: list[dict] = []

    def add(text, expect, kind):
        probes.append({"id": f"p{len(probes) + 1:03d}", "text": text,
                       "expect": expect, "type": kind})

    # 1) 单方面：每方面 正3 负3 中2
    for aspect, bank in PHRASES.items():
        for polarity, k in (("positive", 3), ("negative", 3), ("neutral", 2)):
            pool = bank[polarity] * 3
            rng.shuffle(pool)
            for i in range(k):
                add(_text(pool[i], rng), {aspect: polarity}, f"single_{polarity}")

    # 2) 否定式
    for aspect, sentence in NEGATIONS:
        add(_text(sentence, rng), {aspect: "positive"}, "negation")

    # 3) 双方面混合（极性不同）
    aspects = list(PHRASES)
    pair_k = max(0, n - len(probes) - len(NONE_PROBES))
    for _ in range(pair_k):
        a, b = rng.sample(aspects, 2)
        pa = rng.choice(["positive", "negative"])
        pb = rng.choice(["positive", "negative"])
        sa = rng.choice(PHRASES[a][pa])
        sb = rng.choice(PHRASES[b][pb])
        add(_text(f"{sa}，不过{sb}", rng), {a: pa, b: pb}, "multi")

    # 4) 无方面（strict 与 borderline 分开记，评测时只按 strict 算判空率）
    for sentence, kind in NONE_PROBES[:max(0, n - len(probes))]:
        add(sentence, {}, f"none_{kind}")

    return probes[:n]


def dump(probes: list[dict]) -> None:
    PROBE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with PROBE_FILE.open("w", encoding="utf-8") as f:
        for p in probes:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")


def load() -> list[dict]:
    return [json.loads(line) for line in PROBE_FILE.read_text(encoding="utf-8").splitlines()
            if line.strip()]


# ---------------------------------------------------------------- 评测
def evaluate(probes: list[dict], verbose: bool = True) -> dict:
    reviews = [Review(review_id=p["id"], text=p["text"]) for p in probes]
    results = analyze_reviews(reviews, workers=settings.absa_concurrency, verbose=verbose)
    by_id = {r.review_id: r for r in results}

    tp = fp = fn = 0
    pol_ok = pol_total = 0
    ev_hit = ev_total = 0
    empty_ok = empty_total = 0
    borderline_clean = borderline_total = 0
    per_aspect = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    rows, errors = [], 0

    for p in probes:
        r = by_id.get(p["id"])
        exp = p["expect"]
        if r is None or r.error:
            errors += 1
            continue
        pred = {a.aspect: a.sentiment for a in r.aspects}

        for aspect, senti in pred.items():
            if aspect in exp:
                tp += 1
                per_aspect[aspect]["tp"] += 1
                pol_total += 1
                pol_ok += 1 if exp[aspect] == senti else 0
            else:
                fp += 1
                per_aspect[aspect]["fp"] += 1
        for aspect in exp:
            if aspect not in pred:
                fn += 1
                per_aspect[aspect]["fn"] += 1

        for a in r.aspects:
            ev_total += 1
            ev_hit += 1 if (a.evidence and a.evidence in p["text"]) else 0

        if not exp:
            if p["type"] == "none_strict":
                empty_total += 1
                empty_ok += 1 if not pred else 0
            else:
                borderline_total += 1
                borderline_clean += 1 if not pred else 0

        rows.append({"id": p["id"], "type": p["type"], "text": p["text"],
                     "expect": json.dumps(exp, ensure_ascii=False),
                     "pred": json.dumps({k: SENT_CN.get(v, v) for k, v in pred.items()},
                                        ensure_ascii=False),
                     "hit": len(set(pred) & set(exp)), "miss": len(set(exp) - set(pred)),
                     "extra": len(set(pred) - set(exp))})

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    aspect_table = []
    for aspect, c in sorted(per_aspect.items()):
        p_ = c["tp"] / (c["tp"] + c["fp"]) if c["tp"] + c["fp"] else 0.0
        r_ = c["tp"] / (c["tp"] + c["fn"]) if c["tp"] + c["fn"] else 0.0
        f_ = 2 * p_ * r_ / (p_ + r_) if p_ + r_ else 0.0
        aspect_table.append({"aspect": aspect, "tp": c["tp"], "fp": c["fp"], "fn": c["fn"],
                             "P": round(p_, 3), "R": round(r_, 3), "F1": round(f_, 3)})

    summary = {
        "n_probes": len(probes), "n_errors": errors,
        "aspect_P": round(precision, 3), "aspect_R": round(recall, 3), "aspect_F1": round(f1, 3),
        "polarity_acc": round(pol_ok / pol_total, 3) if pol_total else 0.0,
        "evidence_hit": round(ev_hit / ev_total, 3) if ev_total else 0.0,
        "empty_acc": round(empty_ok / empty_total, 3) if empty_total else 0.0,
        "borderline_clean": round(borderline_clean / borderline_total, 3) if borderline_total else 0.0,
        "n_strict_none": empty_total, "n_borderline_none": borderline_total,
        "tp": tp, "fp": fp, "fn": fn,
    }
    return {"summary": summary, "rows": rows, "per_aspect": aspect_table}


def write_doc(result: dict, probes: list[dict]) -> None:
    s = result["summary"]
    types = defaultdict(int)
    for p in probes:
        types[p["type"]] += 1

    lines = [
        "# 零人工评测体系（一）：构造式探针集",
        "",
        f"- 探针 {s['n_probes']} 条，模型 `{settings.model}`，"
        f"prompt `{settings.prompt_version}`，规则 `{settings.rule_version}`",
        "- 标签来源：**构造时就已知**（拼句子时指定了方面与极性），不来自规则词表，因此不构成循环论证",
        f"- 构成：单方面 {types.get('single_positive', 0) + types.get('single_negative', 0) + types.get('single_neutral', 0)} 条"
        f"（正/负/中性）、否定式 {types.get('negation', 0)} 条、双方面混合 {types.get('multi', 0)} 条、"
        f"无方面 {types.get('none', 0)} 条",
        f"- 失败 {s['n_errors']} 条（模型返回错误，已从指标中剔除）",
        "",
        "## 一、总指标",
        "",
        "| 指标 | 值 | 口径 |",
        "|---|---|---|",
        f"| 方面抽取 P | {s['aspect_P']:.3f} | 预测对的比例（错抽一个方面就扣） |",
        f"| 方面抽取 R | {s['aspect_R']:.3f} | 该抽到的抽到了几条 |",
        f"| 方面抽取 F1 | **{s['aspect_F1']:.3f}** | TP={s['tp']} FP={s['fp']} FN={s['fn']} |",
        f"| 极性准确率 | {s['polarity_acc']:.3f} | 方面抽对的前提下，正/中/负判对的比例 |",
        f"| 证据原文命中 | {s['evidence_hit']:.3f} | evidence 必须能在原文 substring 命中 |",
        f"| 无方面句判空率 | {s['empty_acc']:.3f} | 纯事实句（n={s['n_strict_none']}）该说「没有方面」时是否真说没有 |",
        f"| 边缘句不误抽 | {s['borderline_clean']:.3f} | 字面沾服务/交通的句子（n={s['n_borderline_none']}），抽出来也算可解释，单列不扣分 |",
        "",
        "## 二、分方面",
        "",
        "| 方面 | TP | FP | FN | P | R | F1 |",
        "|---|---|---|---|---|---|---|",
    ]
    for a in result["per_aspect"]:
        lines.append(f"| {a['aspect']} | {a['tp']} | {a['fp']} | {a['fn']} | "
                     f"{a['P']:.2f} | {a['R']:.2f} | {a['F1']:.2f} |")

    weak = [a for a in result["per_aspect"] if a["F1"] < 0.8]
    lines += ["", "## 三、结论与局限", ""]
    if weak:
        lines.append("1. F1 低于 0.8 的方面：" +
                     "、".join(f"{a['aspect']}（{a['F1']:.2f}）" for a in weak) +
                     "，优先查这些方面的词表与提示词。")
    else:
        lines.append("1. 所有方面 F1 均不低于 0.8，方面边界划分可用。")
    lines.append(f"2. 极性准确率 {s['polarity_acc']:.3f}；证据命中 {s['evidence_hit']:.3f}"
                 "——证据是硬约束（必须能在原文命中），这一项掉下来说明模型在编造片段。")
    lines.append("3. 探针句是构造出来的，比真实点评干净，**指标偏乐观**。它证明的是"
                 "「能抽对哪些方面」，不是「在真实分布上有多准」；真实语料的判断依赖"
                 "定性抽样检查与双模型一致性（见 docs/评测体系_一致性.md）。")
    lines.append("4. 该套探针可随时扩量：改 `eval/probe_set.py` 的 `PHRASES` 即可，"
                 f"当前固定种子 {settings.eval_seed}，结果可逐条复现。")
    DOC.parent.mkdir(parents=True, exist_ok=True)
    DOC.write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gen", action="store_true", help="只生成不评测")
    ap.add_argument("--n", type=int, default=settings.probe_size)
    args = ap.parse_args()

    probes = build(args.n, settings.eval_seed)
    dump(probes)
    print(f"已生成 {len(probes)} 条探针 → {PROBE_FILE}")
    if args.gen:
        return

    result = evaluate(probes)
    s = result["summary"]
    print(f"方面 P={s['aspect_P']} R={s['aspect_R']} F1={s['aspect_F1']} "
          f"极性acc={s['polarity_acc']} 证据={s['evidence_hit']} 空判={s['empty_acc']}")
    write_doc(result, probes)
    path = save_result("exp4_probe_set", result["rows"], summary=s,
                       extra={"per_aspect": result["per_aspect"]})
    print(f"报告：{DOC}\n快照：{path}")


if __name__ == "__main__":
    main()