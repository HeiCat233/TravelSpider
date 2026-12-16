# -*- coding: utf-8 -*-
"""Kimi 联网搜索封装的离线测试（不真的打网络）。"""

import pytest

from services import kimi_search


class FakeResp:
    status_code = 200

    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def test_normalize_results_keeps_chunks_and_snippet():
    data = {"search_results": [{
        "title": "翠湖公园 - 简介", "url": "https://example.com/a",
        "site_name": "示例站", "snippet": "", "date": "2026-01-01",
        "authority": "S", "chunks": [{"text": "全年免费开放", "score": 1.2}],
    }]}
    items = kimi_search._normalize_results(data, limit=5)
    assert len(items) == 1
    assert items[0]["snippet"] == "全年免费开放"
    assert items[0]["chunks"] == ["全年免费开放"]
    assert items[0]["authority"] == "S"


def test_search_pro_success_and_cache(monkeypatch):
    kimi_search.clear_cache()
    calls = {"n": 0}

    class FakeSession:
        trust_env = True

        def post(self, url, **kw):
            calls["n"] += 1
            assert url.endswith("/tools/search_pro")
            assert kw["json"]["text_query"] == "翠湖 门票"
            return FakeResp({"search_results": [
                {"title": "翠湖公园", "url": "https://example.com/a",
                 "site_name": "示例", "snippet": "免费", "date": "2026-01-01",
                 "authority": "A", "chunks": []}]})

    monkeypatch.setattr(kimi_search.requests, "Session", lambda: FakeSession())
    monkeypatch.setattr(kimi_search, "_api_key", lambda: "test-key")
    monkeypatch.setattr(kimi_search, "is_live", lambda: True)

    r1 = kimi_search.search_pro("翠湖 门票", limit=3)
    assert r1["engine"] == "Kimi"
    assert len(r1["items"]) == 1
    r2 = kimi_search.search_pro("翠湖 门票", limit=3)
    assert r2.get("cached") is True
    assert calls["n"] == 1


def test_search_pro_failure_does_not_raise(monkeypatch):
    kimi_search.clear_cache()

    class Boom:
        trust_env = True

        def post(self, *a, **kw):
            raise RuntimeError("network down")

    monkeypatch.setattr(kimi_search.requests, "Session", lambda: Boom())
    monkeypatch.setattr(kimi_search, "_api_key", lambda: "test-key")
    monkeypatch.setattr(kimi_search, "is_live", lambda: True)
    res = kimi_search.search_pro("测试")
    assert res["items"] == []
    assert "network down" in res["error"]


def test_search_pro_disabled_returns_error(monkeypatch):
    monkeypatch.setattr(kimi_search, "is_live", lambda: False)
    res = kimi_search.search_pro("测试")
    assert res["items"] == []
    assert res["error"]
