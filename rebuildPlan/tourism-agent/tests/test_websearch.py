# -*- coding: utf-8 -*-
"""联网检索与事实型决策的离线测试（不真的打网络）。"""

from services import websearch


HTML = """
<li class="b_algo"><h2><a href="https://example.com/a">翠湖公园 - 官方简介</a></h2>
<p>翠湖公园位于昆明五华区，&#0183;免费开放。</p></li>
<li class="b_algo"><h2><a href="https://www.bing.com/ck/a?u=a1aHR0cHM6Ly9leGFtcGxlLmNvbS9i&ntb=1">公交线路</a></h2>
<p>可乘地铁 1 号线转公交到达。</p></li>
"""


def test_parse_extracts_title_snippet_and_real_url():
    items = websearch._parse(HTML, limit=3)
    assert len(items) == 2
    assert "翠湖公园" in items[0]["title"]
    assert "免费开放" in items[0]["snippet"]
    assert items[1]["url"] == "https://example.com/b"


def test_bing_search_failure_does_not_raise(monkeypatch):
    class Boom:
        trust_env = True

        def get(self, *a, **kw):
            raise RuntimeError("network down")

    monkeypatch.setattr(websearch.requests, "Session", lambda: Boom())
    res = websearch.bing_search("测试")
    assert res["items"] == []
    assert "network down" in res["error"]


def test_decision_fact_uses_websearch_findings(monkeypatch):
    from tourmind.agents.nodes import decision_node
    from tourmind.agents.state import initial_state
    from tourmind import llm

    monkeypatch.setattr(llm, "is_live", lambda: False)
    state = initial_state("翠湖公园门票多少钱")
    state["intent"] = "fact"
    state["findings"] = [{"node": "websearch", "items": [
        {"title": "翠湖公园简介", "url": "https://example.com/a",
         "snippet": "全年免费开放"}]}]
    out = decision_node(state)
    assert "联网检索" in out["answer"]
    assert "翠湖公园简介" in out["answer"]
