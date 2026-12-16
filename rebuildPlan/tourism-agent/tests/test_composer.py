# -*- coding: utf-8 -*-
"""多维度生成器与联网检索节点的离线测试（mock Kimi，不花 token）。"""

from workflow import planner
from workflow.nodes import composer, decision, websearch
from workflow.state import initial_state


ITEMS = [{
    "title": "翠湖公园 - 官方简介", "url": "https://example.com/a",
    "site_name": "示例文旅", "snippet": "全年免费开放，地铁可达",
    "date": "2026-01-01", "authority": "S", "chunks": ["免费开放"],
}, {
    "title": "昆明周边美食", "url": "https://example.com/b",
    "site_name": "美食指南", "snippet": "米线、汽锅鸡",
    "date": "2026-02-01", "authority": "A", "chunks": [],
}]


def test_normalize_filters_citations_and_rebuilds_sources():
    raw = {
        "title": "翠湖值得去",
        "summary": "口碑稳，免费开放",
        "sections": [
            {"id": "local", "title": "本地口碑", "icon": "local",
             "content": "负面占比 17.9%", "bullets": ["环境好"],
             "citations": [1, 9, "x"]},
            {"title": "避坑提醒", "icon": "risk", "bullets": ["注意价格"]},
        ],
        "sources": [{"index": 1, "url": "https://fake.example/evil"}],
    }
    st = composer._normalize(raw, ITEMS)
    assert st is not None
    assert len(st["sections"]) == 2
    assert st["sections"][0]["citations"] == [1]
    assert [s["url"] for s in st["sources"]] == [
        "https://example.com/a", "https://example.com/b"]
    assert st["sources"][0]["authority"] == "S"


def test_normalize_returns_none_without_sections():
    assert composer._normalize({"title": "x", "sections": []}, ITEMS) is None
    assert composer._normalize({"sections": [{"title": ""}]}, ITEMS) is None


def test_structured_to_text_contains_sections():
    st = composer._normalize({
        "title": "结论", "summary": "摘要",
        "sections": [{"title": "本地口碑", "content": "内容",
                      "bullets": ["要点一"]}],
    }, ITEMS)
    text = composer.structured_to_text(st)
    assert "结论" in text and "本地口碑" in text and "要点一" in text


def test_decision_live_uses_kimi_structured(monkeypatch):
    from core import llm

    monkeypatch.setattr(llm, "is_live", lambda: True)

    def fake_chat_json(system, user, **kw):
        return {
            "title": "翠湖片区口碑稳",
            "summary": "负面占比 17.9%，适合首次来昆明",
            "sections": [
                {"id": "local", "title": "本地口碑", "icon": "local",
                 "content": "负面 116 条 / 共 781 条（14.9%）",
                 "bullets": ["环境与交通好评集中"], "citations": [1]},
                {"id": "realtime", "title": "实时信息", "icon": "realtime",
                 "bullets": ["免费开放"], "citations": [1]},
                {"id": "personal", "title": "为你推荐", "icon": "personal",
                 "bullets": ["适合亲子出行"], "citations": []},
            ],
        }

    monkeypatch.setattr(llm, "chat_json", fake_chat_json)

    state = initial_state("昆明哪些景区值得推荐？")
    state["intent"] = "recommend"
    state["plan"] = ["issue", "trend", "websearch", "decision"]
    state["findings"] = [{"node": "websearch", "queries": ["q1"],
                          "items": ITEMS, "elapsed": 0.1}]
    out = decision.decision_node(state)
    assert out["structured"]["sections"]
    assert out["structured"]["sources"][0]["url"] == "https://example.com/a"
    assert "翠湖片区口碑稳" in out["answer"]


def test_decision_live_falls_back_when_composer_fails(monkeypatch):
    from core import llm

    monkeypatch.setattr(llm, "is_live", lambda: True)

    def boom(*a, **kw):
        raise RuntimeError("llm down")

    monkeypatch.setattr(llm, "chat_json", boom)
    state = initial_state("昆明站抱怨什么")
    state["intent"] = "single_object"
    state["filters"] = {"object_name": "昆明站片区酒店"}
    state["findings"] = [{"node": "issue", "issues": [
        {"aspect": "设施", "count": 407, "sample_ids": []}]}]
    out = decision.decision_node(state)
    assert "structured" not in out
    assert out["answer"].startswith("在昆明站片区酒店")


def test_build_search_queries_by_intent():
    qs = planner._build_search_queries("翠湖值得去吗", "翠湖片区酒店", "single_object")
    assert qs and "翠湖" in qs[0]
    fact = planner._build_search_queries("翠湖门票多少钱", None, "fact")
    assert fact == ["翠湖门票多少钱"]
    assert planner._build_search_queries("写诗", None, "direct") == []
    rec = planner._build_search_queries("带孩子去昆明哪里玩", None, "recommend")
    assert any("孩子" in q or "亲子" in q or "带娃" in q for q in rec)
    # 对象就是昆明时，检索词不出现「昆明 昆明」重复
    rec_city = planner._build_search_queries("昆明哪些景区值得推荐？", "昆明", "recommend")
    assert all("昆明 昆明" not in q for q in rec_city)
    # 差评挖掘意图的检索词要落在差评/吐槽/避坑方向
    neg = planner._build_search_queries("昆明哪些地方差评比较多？", "昆明", "overview")
    assert any(any(k in q for k in ("差评", "吐槽", "避坑", "投诉")) for q in neg)


def test_normalize_source_site_falls_back_to_domain():
    items = [{"title": "无站点名", "url": "https://www.example.com/x",
              "snippet": "s", "chunks": []}]
    st = composer._normalize({
        "title": "t", "summary": "s",
        "sections": [{"title": "本地口碑", "bullets": ["b"]}],
    }, items)
    assert st["sources"][0]["site_name"] == "www.example.com"


def test_normalize_strips_inline_citation_markers():
    st = composer._normalize({
        "title": "翠湖值得去[1]",
        "summary": "免费开放[2]，适合亲子。",
        "sections": [{
            "title": "门票实况",
            "content": "大门票免费[1]。",
            "bullets": ["无需购票[1]", "观鸥季在冬季 [2]"],
            "citations": [1, 2],
        }],
    }, ITEMS)
    assert st["title"] == "翠湖值得去"
    assert st["summary"] == "免费开放，适合亲子。"
    sec = st["sections"][0]
    assert sec["content"] == "大门票免费。"
    assert sec["bullets"] == ["无需购票", "观鸥季在冬季"]


def test_websearch_node_merges_queries(monkeypatch):
    def fake_search(q, limit=5):
        if q == "q1":
            return {"query": q, "engine": "Kimi", "elapsed": 0.1,
                    "items": [ITEMS[0], ITEMS[1]]}
        return {"query": q, "engine": "Kimi", "elapsed": 0.2,
                "items": [ITEMS[1]]}

    monkeypatch.setattr(websearch.kimi_search, "search_pro", fake_search)
    monkeypatch.setattr(websearch, "bing_search",
                        lambda q, limit=3: {"items": [], "query": q})
    state = initial_state("测试")
    state["search_queries"] = ["q1", "q2"]
    out = websearch.websearch_node(state)
    f = out["findings"][0]
    assert f["queries"] == ["q1", "q2"]
    assert len(f["items"]) == 2  # 按 URL 去重
    assert f["engine"] == "Kimi"
