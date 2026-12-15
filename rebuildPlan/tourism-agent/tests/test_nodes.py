# -*- coding: utf-8 -*-
"""节点测试：给定 state，输出结构必须齐（防再出现 findings 取空变 {} 的回归）。"""

import pytest

from tourmind.agents.nodes import (decision_node, issue_node, sentiment_node,
                                   trend_node)
from tourmind.agents.state import initial_state


@pytest.fixture(autouse=True)
def no_llm(monkeypatch):
    """节点测试一律不调模型：走规则/纯统计分支，保证离线可跑、零成本。"""
    from tourmind import llm
    monkeypatch.setattr(llm, "is_live", lambda: False)


def _state(q, object_name=None):
    s = initial_state(q)
    if object_name:
        s["filters"] = {"object_name": object_name}
    return s


def test_issue_node_shape():
    out = issue_node(_state("昆明站片区酒店抱怨什么", "昆明站片区酒店"))
    finding = out["findings"][0]
    assert finding["node"] == "issue"
    assert finding["issues"] and "aspect" in finding["issues"][0]
    assert out["trace"][0]["node"] == "issue"


def test_issue_node_group_by_object():
    out = issue_node(_state("哪个片区的问题最集中"))
    assert out["findings"][0]["group_by"] == "object"


def test_trend_node_has_change_pct():
    out = trend_node(_state("石林有变化吗", "石林景区周边民宿"))
    f = out["findings"][0]
    for key in ("points", "recent_3m_avg", "prior_avg", "change_pct", "alert"):
        assert key in f


def test_sentiment_node_runs_with_rules():
    out = sentiment_node(_state("抽样看方面", "昆明站片区酒店"))
    f = out["findings"][0]
    assert f["node"] == "sentiment"
    assert f["analyzed"] > 0
    assert "negative_aspects" in f


def test_decision_prefixes_object_name():
    """回归：答案必须点明对象，否则用户看不出在说谁。"""
    state = _state("昆明站抱怨什么", "昆明站片区酒店")
    state.update(issue_node(state))
    out = decision_node(state)
    assert out["answer"].startswith("在昆明站片区酒店")


def test_decision_direct_intent_explains_scope():
    state = initial_state("帮我写一首诗")
    state["intent"] = "direct"
    out = decision_node(state)
    assert "不在本系统的分析范围内" in out["answer"]


def test_decision_uncovered_object_lists_alternatives():
    state = _state("大理古城怎么样", "大理古城")
    state.update(issue_node(state))
    out = decision_node(state)
    assert "没有" in out["answer"] or "覆盖" in out["answer"]