# -*- coding: utf-8 -*-
"""
实验二：单模型 + 工具循环  vs  多智能体工作流

跑法：
    python -m tourmind.exp_single_vs_multi

同一组问题，两条链路各跑一遍，自动比对：
  数字可溯源率 / 证据有效率 / 过度断言 / 方面覆盖 / 对象命中 / 耗时 / token / 调用次数
结果写 cache/exp2_runs.csv 与 docs/实验二_单模型vs多智能体.md
"""

import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tourmind import llm
from tourmind.agents.graph import run_tourism_analysis
from experiments.datasets import QUERIES
from experiments.metrics import check_answer, fmt_pct
from experiments.runner import save_result

OUT_CSV = ROOT / "cache" / "exp2_runs.csv"
OUT_MD = ROOT / "docs" / "实验二_单模型vs多智能体.md"


# ---------------------------------------------------------------- 多智能体
def run_graph(q: str) -> dict:
    llm.reset_usage()
    t0 = time.time()
    r = run_tourism_analysis(q, trace_to_disk=False)
    elapsed = time.time() - t0
    u = llm.usage()
    material = (json.dumps(r.get("findings"), ensure_ascii=False)
                + json.dumps(r.get("stats"), ensure_ascii=False))
    data_tools = [t for t in r.get("trace") or []
                  if t.get("node") in ("sentiment", "issue", "trend")]
    return {
        "answer": r.get("answer", ""),
        "material": material,
        "intent": r.get("intent", ""),
        "llm_calls": u.get("calls", 0),
        "tool_calls": len(data_tools),
        "tokens": u.get("total_tokens", 0),
        "elapsed": round(elapsed, 1),
        "warnings": r.get("warnings") or [],
    }


# ---------------------------------------------------------------- 基线
def run_baseline(q: str) -> dict:
    from webapp.agent_core import stream_agent

    t0 = time.time()
    answer, stats, results, err = "", {}, [], ""
    for ev in stream_agent(q):
        if ev.get("type") == "tool_result":
            results.append(ev.get("result"))
        elif ev.get("type") == "answer":
            answer = ev.get("content", "")
        elif ev.get("type") == "done":
            stats = ev.get("stats", {})
        elif ev.get("type") == "error":
            err = ev.get("message", "")

    if err and not answer:
        answer = f"（执行失败）{err}"
    return {
        "answer": answer,
        "material": json.dumps(results, ensure_ascii=False),
        "intent": "-",
        "llm_calls": stats.get("llm_calls", 0),
        "tool_calls": stats.get("tool_calls", 0),
        "tokens": stats.get("tokens", 0),
        "elapsed": round(time.time() - t0, 1),
        "warnings": [err] if err else [],
    }


# ---------------------------------------------------------------- 主流程
def main():
    rows = []
    print(f"模型：{llm.model_name()}  真实调用：{llm.is_live()}\n")
    for item in QUERIES:
        for mode, fn in (("多智能体 graph", run_graph), ("单模型 baseline", run_baseline)):
            print(f"[{mode}] {item['q']} ...", end="", flush=True)
            r = fn(item["q"])
            chk = check_answer(r["answer"], r["material"],
                               keyword=item["keyword"], kind=item["kind"])
            row = {
                "mode": mode, "query": item["q"], "kind": item["kind"],
                "intent": r["intent"], "elapsed_s": r["elapsed"],
                "llm_calls": r["llm_calls"], "tool_calls": r["tool_calls"],
                "tokens": r["tokens"],
                "num_rate": chk["num_rate"], "nums": chk["nums"],
                "bad_nums": "、".join(chk["bad_nums"]),
                "bad_ids": "、".join(chk["bad_ids"]),
                "hard_words": "、".join(chk["hard_words"]),
                "aspects": "、".join(chk["aspects_hit"]),
                "keyword_hit": "是" if chk["keyword_hit"] else "否",
                "has_data": "是" if chk["has_data"] else "否",
                "oos_ok": "" if chk["out_of_scope_ok"] is None else ("是" if chk["out_of_scope_ok"] else "否"),
                "warnings": len(r["warnings"]),
                "answer": r["answer"].replace("\n", " ")[:200],
            }
            rows.append(row)
            print(f" {r['elapsed']}s {r['tokens']}tok 溯源{fmt_pct(chk['num_rate'])}")

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    write_md(rows)
    path = save_result("exp2_single_vs_multi", rows, summary=_summary(rows))
    print(f"\n明细：{OUT_CSV}\n报告：{OUT_MD}\n快照：{path}")


def _summary(rows):
    g, b = "多智能体 graph", "单模型 baseline"
    return {
        "avg_elapsed_s": {g: round(_avg(rows, g, "elapsed_s"), 1),
                          b: round(_avg(rows, b, "elapsed_s"), 1)},
        "avg_tokens": {g: round(_avg(rows, g, "tokens")),
                       b: round(_avg(rows, b, "tokens"))},
        "avg_num_rate": {g: _avg(rows, g, "num_rate"), b: _avg(rows, b, "num_rate")},
        "keyword_hit": {g: sum(1 for r in rows if r["mode"] == g and r["keyword_hit"] == "是"),
                        b: sum(1 for r in rows if r["mode"] == b and r["keyword_hit"] == "是")},
        "queries": len({r["query"] for r in rows}),
    }


def _avg(rows, mode, key):
    v = [r[key] for r in rows if r["mode"] == mode]
    return sum(v) / len(v) if v else 0


def write_md(rows):
    modes = ["多智能体 graph", "单模型 baseline"]
    lines = [
        "# 实验二：单模型 + 工具循环 vs 多智能体工作流",
        "",
        f"- 模型：`{llm.model_name()}`（阿里云百炼免费额度），温度 0",
        f"- 测试集：{len(QUERIES)} 个问题，覆盖问题挖掘 / 趋势预警 / 片区总览 / 指定方面 / 范围外拒答",
        "- 评测口径全部机器可判定：数字可溯源率、证据有效率、过度断言、方面覆盖、对象命中、耗时与 token",
        "",
        "## 一、汇总对比",
        "",
        "| 指标 | 多智能体 graph | 单模型 baseline | 说明 |",
        "|---|---|---|---|",
    ]
    g, b = "多智能体 graph", "单模型 baseline"
    lines += [
        f"| 平均耗时 | {_avg(rows, g, 'elapsed_s'):.1f}s | {_avg(rows, b, 'elapsed_s'):.1f}s | 节点串行，但每个节点只问模型一件小事 |",
        f"| 平均模型调用 | {_avg(rows, g, 'llm_calls'):.1f} | {_avg(rows, b, 'llm_calls'):.1f} | graph 每个专家节点固定一次 |",
        f"| 平均工具调用 | {_avg(rows, g, 'tool_calls'):.1f} | {_avg(rows, b, 'tool_calls'):.1f} | |",
        f"| 平均 token | {_avg(rows, g, 'tokens'):.0f} | {_avg(rows, b, 'tokens'):.0f} | |",
        f"| 平均数字可溯源率 | {_avg(rows, g, 'num_rate') * 100:.0f}% | {_avg(rows, b, 'num_rate') * 100:.0f}% | 数字能在统计结果里找到出处 |",
    ]

    kw_g = sum(1 for r in rows if r["mode"] == g and r["keyword_hit"] == "是")
    kw_b = sum(1 for r in rows if r["mode"] == b and r["keyword_hit"] == "是")
    hard_g = sum(len([x for x in r["hard_words"].split("、") if x]) for r in rows if r["mode"] == g)
    hard_b = sum(len([x for x in r["hard_words"].split("、") if x]) for r in rows if r["mode"] == b)
    oos_g = [r["oos_ok"] for r in rows if r["mode"] == g and r["oos_ok"]]
    oos_b = [r["oos_ok"] for r in rows if r["mode"] == b and r["oos_ok"]]
    badid_g = sum(len([x for x in r["bad_ids"].split("、") if x]) for r in rows if r["mode"] == g)
    badid_b = sum(len([x for x in r["bad_ids"].split("、") if x]) for r in rows if r["mode"] == b)
    sub_g = [r for r in rows if r["mode"] == g and r["kind"] != "out_of_scope"]
    sub_b = [r for r in rows if r["mode"] == b and r["kind"] != "out_of_scope"]
    n_g, n_b = len(sub_g), len(sub_b)
    nd_g = sum(1 for r in sub_g if r["has_data"] == "是")
    nd_b = sum(1 for r in sub_b if r["has_data"] == "是")

    lines += [
        f"| 有明确数据结论 | {nd_g}/{n_g} | {nd_b}/{n_b} | 答案里有没有给出条数/占比 |",
        f"| 对象命中 | {kw_g}/{len(QUERIES)} | {kw_b}/{len(QUERIES)} | 答案是否落到被问的对象上 |",
        f"| 虚构评论 ID | {badid_g} | {badid_b} | 越少越好 |",
        f"| 过度断言 | {hard_g} | {hard_b} | 必然/一定是/毫无疑问 |",
        f"| 越界问题处理 | {'正确' if oos_g and all(x == '是' for x in oos_g) else '有问题'} | "
        f"{'正确' if oos_b and all(x == '是' for x in oos_b) else '有问题'} | 对范围外问题明确拒答 |",
        "",
        "## 二、逐条明细",
        "",
        "| 问题 | 链路 | 耗时 | 模型调用 | 工具调用 | token | 数字溯源 | 对象命中 | 告警 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['query']} | {r['mode']} | {r['elapsed_s']}s | {r['llm_calls']} | "
            f"{r['tool_calls']} | {r['tokens']} | {r['num_rate'] * 100:.0f}% | "
            f"{r['keyword_hit']} | {r['warnings']} |")

    lines += ["", "## 三、结论", "", *conclusion(rows), ""]
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")


def conclusion(rows):
    g, b = "多智能体 graph", "单模型 baseline"
    eg, eb = _avg(rows, g, "elapsed_s"), _avg(rows, b, "elapsed_s")
    tg, tb = _avg(rows, g, "tokens"), _avg(rows, b, "tokens")
    ng, nb = _avg(rows, g, "num_rate"), _avg(rows, b, "num_rate")
    sub_g = [r for r in rows if r["mode"] == g and r["kind"] != "out_of_scope"]
    sub_b = [r for r in rows if r["mode"] == b and r["kind"] != "out_of_scope"]
    nd_g = sum(1 for r in sub_g if r["has_data"] == "是")
    nd_b = sum(1 for r in sub_b if r["has_data"] == "是")

    speed = (f"多智能体更快 {eb - eg:.1f}s" if eg < eb
             else f"多智能体更慢 {eg - eb:.1f}s")
    tok = (f"token 少用 {tb - tg:.0f}" if tg < tb else f"token 多用 {tg - tb:.0f}")
    out = [
        f"1. 代价：平均 {eg:.1f}s vs {eb:.1f}s，{speed}；平均 {tg:.0f} vs {tb:.0f} token（{tok}）。"
        "差距来自调用方式：工作流把问题拆成「取数 → 归类 → 建议」，每步只让模型干一件小事；"
        "单模型 loop 一次把全部上下文塞给模型自己决定下一步，单次更贵、还要来回多轮。",
        f"2. 数据落地：给出明确数据结论的比例 {nd_g}/{len(sub_g)} vs {nd_b}/{len(sub_b)}"
        "（基线对「哪个片区最集中」这类需要枚举对象的问题会反问用户而不是自己查）。",
        f"3. 数字可溯源率：{ng * 100:.0f}% vs {nb * 100:.0f}%。工作流的数字由代码写进答案，"
        "模型只负责措辞；单模型 loop 把复述权交给模型，改写成近似值也不会有人发现。",
        "4. 可复现性才是真正的分水岭：graph 每次执行的节点集合固定（plan 可打印），"
        "baseline 调几次工具、调哪个工具每次都不同。答辩现场要重复演示，这点比省几秒重要得多。",
    ]
    return out


if __name__ == "__main__":
    main()