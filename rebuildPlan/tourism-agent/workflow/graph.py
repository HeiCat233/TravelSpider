# -*- coding: utf-8 -*-
"""
工作流装配。

图结构（不并行扇出，牺牲一点速度换可复现性）：

    START → supervisor
              ├─ sentiment → (issue) → (trend) ┐
              ├─ issue ────→ (trend) ──────────┤
              ├─ trend ────────────────────────┤
              └─ decision ←────────────────────┘
                    ↓
                  review → compose → END

括号里的节点走不走，由 supervisor 给出的 plan 决定。

build_graph(disable=...) 用于实验三的节点消融：把某个节点摘掉重新装配，
其余连线自动短路到下一个可用节点，保证图仍然能跑到 END。
"""

from langgraph.graph import END, START, StateGraph

from workflow.nodes import (compose_node, decision_node, issue_node,
                            review_node, sentiment_node, trend_node,
                            websearch_node)
from workflow.planner import supervisor
from workflow.routing import _router
from workflow.state import AgentState, initial_state

EXPERT_NODES = {
    "sentiment": sentiment_node,
    "issue": issue_node,
    "trend": trend_node,
    "websearch": websearch_node,
    "decision": decision_node,
    "review": review_node,
    "compose": compose_node,
}


def build_graph(disable=()):
    disable = set(disable)
    on = lambda name: name not in disable

    g = StateGraph(AgentState)
    g.add_node("supervisor", supervisor)
    for name, fn in EXPERT_NODES.items():
        if on(name):
            g.add_node(name, fn)

    tail = "review" if on("review") else "compose"
    g.add_edge(START, "supervisor")

    # supervisor 之后：按 plan 走专家节点，plan 里的都不可用就直接到收尾
    first = tuple("sentiment issue trend websearch decision".split())
    avail_first = [n for n in first if on(n)]
    if avail_first:
        g.add_conditional_edges("supervisor", _router(first, set(avail_first)),
                                {n: n for n in avail_first})
    else:
        g.add_edge("supervisor", tail)

    # 专家节点之间
    chains = (("sentiment", ("issue", "trend", "websearch", "decision")),
              ("issue", ("trend", "websearch", "decision")),
              ("trend", ("issue", "websearch", "decision")),
              ("websearch", ("decision",)))
    for src, cands in chains:
        if not on(src):
            continue
        avail = [c for c in cands if on(c)]
        if avail:
            g.add_conditional_edges(src, _router(cands, set(avail)), {c: c for c in avail})
        else:
            g.add_edge(src, tail)

    if on("decision"):
        g.add_edge("decision", tail)
    if on("review"):
        g.add_edge("review", "compose")
    g.add_edge("compose", END)
    return g.compile()


def run_tourism_analysis(query: str, graph=None, trace_to_disk: bool = True) -> dict:
    """兼容旧入口（历史上从 graph 导入）。新代码请用 `from workflow.entry import ...`。"""
    from workflow.entry import run_tourism_analysis as _entry
    return _entry(query, graph=graph, trace_to_disk=trace_to_disk)
