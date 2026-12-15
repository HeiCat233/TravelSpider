# -*- coding: utf-8 -*-
"""
一站式自检脚本。

    python -m tourmind.run_demo            # 全部跑一遍
    python -m tourmind.run_demo absa       # 只测 ABSA
    python -m tourmind.run_demo graph      # 只测工作流
"""

import sys
import time

from . import llm
from .absa import analyze_reviews
from .agents.graph import run_tourism_analysis
from .tools import data_access as da


def demo_absa(n=5):
    print("\n" + "=" * 60)
    print(f"ABSA 自检（引擎：{'LLM ' + llm.model_name() if llm.is_live() else '规则降级'}）")
    print("=" * 60)
    rows = da.query_reviews(limit=n)
    t0 = time.time()
    results = analyze_reviews(rows, force_rules=not llm.is_live())
    for r in results:
        src = next((x for x in rows if x["review_id"] == r.review_id), {})
        print(f"\n[{r.review_id}] {src.get('text', '')[:70]}")
        print(f"  整体：{r.overall}   引擎：{r.model}")
        for a in r.aspects:
            ok = "✓" if a.evidence in src.get("text", "") else "✗"
            print(f"    - {a.aspect:<3} {a.sentiment:<8} 证据{ok}：{a.evidence[:30]}")
    print(f"\n耗时 {time.time() - t0:.2f}s，token 用量：{llm.usage()}")


def demo_graph():
    queries = [
        "石林景区周边民宿最近游客主要抱怨什么？",
        "长水机场片区酒店的负面评论是在变多还是变少？",
        "哪个片区的问题最集中？",
    ]
    for q in queries:
        print("\n" + "=" * 60)
        print(f"问：{q}")
        print("=" * 60)
        t0 = time.time()
        out = run_tourism_analysis(q)
        print(f"意图：{out['intent']}   计划：{' → '.join(out['plan'])}")
        print(f"执行轨迹：{' → '.join(t['node'] for t in out['trace'])}")
        print(f"\n{out['answer']}")
        if out["evidence_reviews"]:
            print("\n证据：")
            for e in out["evidence_reviews"][:3]:
                print(f"  {e['review_id']}（{e['comment_date']}）{e['snippet'][:40]}")
        if out["warnings"]:
            print("\n⚠ 审核提示：")
            for w in out["warnings"]:
                print(f"  - {w}")
        print(f"\n耗时 {time.time() - t0:.2f}s")


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "all"
    if arg in ("all", "absa"):
        demo_absa()
    if arg in ("all", "graph"):
        demo_graph()