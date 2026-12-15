# -*- coding: utf-8 -*-
"""联网检索节点：给事实型问题补充公开网页摘要（Bing）。"""

from services.websearch import bing_search
from workflow.nodes.base import safe


@safe("websearch")
def websearch_node(state):
    query = (state.get("query") or "").strip()
    res = bing_search(query, limit=3)
    items = res.get("items") or []
    return {"findings": [{"node": "websearch", "query": query,
                          "engine": res.get("engine", "Bing"),
                          "ok": not res.get("error") and bool(items),
                          "error": res.get("error"),
                          "elapsed": res.get("elapsed"),
                          "items": items}]}
