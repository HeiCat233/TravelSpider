# -*- coding: utf-8 -*-
"""图装配与路由测试：不跑模型，只测跳转逻辑与消融装配。"""

from tourmind.agents.graph import _router, build_graph


def test_router_follows_plan_order():
    route = _router(("sentiment", "issue", "trend", "decision"),
                    {"sentiment", "issue", "trend", "decision"})
    state = {"plan": ["issue", "trend", "decision"], "trace": []}
    assert route(state) == "issue"


def test_router_skips_executed_node():
    """回归：trend↔issue 曾经互相回跳到 10007 层。"""
    route = _router(("trend", "issue", "decision"), {"trend", "issue", "decision"})
    state = {"plan": ["trend", "issue", "decision"],
             "trace": [{"node": "trend"}]}
    assert route(state) == "issue"
    state["trace"].append({"node": "issue"})
    assert route(state) == "decision"


def test_router_skips_disabled_node():
    """消融：sentiment 被摘掉时，plan 里的 sentiment 直接跳过。"""
    route = _router(("sentiment", "issue", "trend", "decision"),
                    {"issue", "trend", "decision"})
    assert route({"plan": ["sentiment", "decision"], "trace": []}) == "decision"


def test_router_falls_back_to_last_enabled():
    route = _router(("issue", "trend", "decision"), {"decision"})
    assert route({"plan": ["issue", "trend"], "trace": []}) == "decision"


def test_build_full_graph_compiles():
    g = build_graph()
    assert "supervisor" in g.get_graph().nodes
    assert "review" in g.get_graph().nodes


def test_build_graph_without_review():
    g = build_graph(disable=("review",))
    assert "review" not in g.get_graph().nodes
    # 决策节点仍要能走到 compose 收尾
    assert "compose" in g.get_graph().nodes


def test_build_graph_without_sentiment():
    g = build_graph(disable=("sentiment",))
    assert "sentiment" not in g.get_graph().nodes