# -*- coding: utf-8 -*-
"""联网检索节点：调用 Kimi 联网搜索（/v1/tools/search_pro），多查询并发。

降级链：Kimi 搜索 → Bing 摘要（免费兜底）→ 空结果（不阻塞主回答）。
"""

from concurrent.futures import ThreadPoolExecutor

from services import kimi_search
from services.websearch import bing_search
from workflow.nodes.base import safe


def _search_one(query: str) -> dict:
    """单个检索词：优先 Kimi，失败/无结果回退 Bing。"""
    res = kimi_search.search_pro(query, limit=5)
    if res.get("items"):
        return res
    fb = bing_search(query, limit=3)
    if fb.get("items"):
        fb["engine"] = "Bing(降级)"
        return fb
    return res if res.get("error") else fb


@safe("websearch")
def websearch_node(state):
    queries = [q for q in (state.get("search_queries") or []) if q and q.strip()]
    if not queries:
        q = (state.get("query") or "").strip()
        queries = [q] if q else []

    if not queries:
        return {"findings": [{"node": "websearch", "queries": [],
                              "query": "", "engine": "Kimi", "ok": False,
                              "error": "无检索词", "elapsed": 0.0, "items": []}]}

    workers = min(3, len(queries))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(_search_one, queries))

    items, seen = [], set()
    for r in results:
        for it in (r.get("items") or []):
            key = it.get("url") or it.get("title") or ""
            if key in seen:
                continue
            seen.add(key)
            items.append({**it, "query": r.get("query", "")})

    errors = [r.get("error") for r in results if r.get("error")]
    elapsed = round(sum(float(r.get("elapsed") or 0) for r in results), 2)
    engine = next((r.get("engine") for r in results if r.get("engine")), "Kimi")
    return {"findings": [{
        "node": "websearch",
        "queries": queries,
        "query": queries[0],
        "engine": engine,
        "ok": bool(items),
        "error": "; ".join(str(e) for e in errors)[:200] if errors and not items else None,
        "elapsed": elapsed,
        "items": items[:8],
    }]}
