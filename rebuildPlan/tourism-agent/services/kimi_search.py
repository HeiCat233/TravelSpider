# -*- coding: utf-8 -*-
"""Kimi 联网搜索（Moonshot /v1/tools/search_pro）封装。

- 复用现有 Kimi API Key（LLM_API_KEY / MOONSHOT_API_KEY 均可）；
- 返回结构化结果（标题 / 链接 / 站点 / 日期 / 权威等级 / 正文片段）；
- 内存 TTL 缓存（默认 24 小时），避免相同查询重复计费；
- 任何失败都返回 error 字段，不抛异常，由调用方决定降级。
"""

from __future__ import annotations

import os
import threading
import time

import requests

DEFAULT_BASE = "https://api.moonshot.cn/v1"
_CACHE: dict[str, tuple[float, dict]] = {}
_LOCK = threading.Lock()


def _api_key() -> str:
    return (os.getenv("KIMI_SEARCH_API_KEY")
            or os.getenv("MOONSHOT_API_KEY")
            or os.getenv("LLM_API_KEY")
            or "")


def _base_url() -> str:
    base = os.getenv("KIMI_SEARCH_BASE_URL") or os.getenv("LLM_BASE_URL") or DEFAULT_BASE
    return base.rstrip("/")


def is_live() -> bool:
    """是否启用 Kimi 联网搜索（有 Key 且未被显式关闭）。"""
    return bool(_api_key()) and os.getenv("KIMI_SEARCH", "1") != "0"


def _cache_ttl() -> int:
    try:
        return int(os.getenv("KIMI_SEARCH_CACHE_TTL", "86400"))
    except ValueError:
        return 86400


def clear_cache() -> None:
    with _LOCK:
        _CACHE.clear()


def _cache_get(key: str):
    now = time.time()
    with _LOCK:
        hit = _CACHE.get(key)
        if not hit:
            return None
        ts, val = hit
        if now - ts > _cache_ttl():
            _CACHE.pop(key, None)
            return None
        return val


def _cache_set(key: str, val: dict) -> None:
    with _LOCK:
        _CACHE[key] = (time.time(), val)


def _normalize_results(data: dict, limit: int) -> list[dict]:
    items = []
    for r in (data.get("search_results") or [])[:limit]:
        chunks = r.get("chunks") or []
        snippet = (r.get("snippet") or "").strip()
        if not snippet and chunks:
            snippet = (chunks[0].get("text") or "").strip()
        items.append({
            "title": (r.get("title") or "")[:120],
            "url": (r.get("url") or "")[:300],
            "site_name": (r.get("site_name") or "")[:60],
            "snippet": snippet[:400],
            "date": r.get("date") or "",
            "authority": r.get("authority") or "",
            "chunks": [(c.get("text") or "")[:300] for c in chunks[:3]],
        })
    return items


def search_pro(text_query: str, limit: int = 5, timeout: float = 20.0,
               sites: list[str] | None = None,
               time_window: dict | None = None) -> dict:
    """调用 Kimi 联网搜索 Pro，返回 {query, engine, items, elapsed}；失败不抛异常。"""
    started = time.time()
    text_query = (text_query or "").strip()
    if not text_query:
        return {"query": "", "engine": "Kimi", "items": [],
                "error": "empty query", "elapsed": 0.0}
    if not is_live():
        return {"query": text_query, "engine": "Kimi", "items": [],
                "error": "未配置 Kimi API Key 或已关闭联网搜索",
                "elapsed": 0.0}

    cache_key = f"{_base_url()}|{text_query}|{limit}|{sites}|{time_window}"
    hit = _cache_get(cache_key)
    if hit is not None:
        return {**hit, "cached": True}

    body = {"text_query": text_query, "limit": max(1, min(int(limit), 20))}
    if sites:
        body["sites"] = sites[:5]
    if time_window:
        body["time_window"] = time_window

    session = requests.Session()
    session.trust_env = False  # 绕开 Windows 系统代理（会中断 TLS）
    try:
        resp = session.post(
            f"{_base_url()}/tools/search_pro",
            headers={"Authorization": f"Bearer {_api_key()}",
                     "Content-Type": "application/json"},
            json=body,
            timeout=timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        out = {"query": text_query, "engine": "Kimi",
               "items": _normalize_results(data, limit),
               "http": resp.status_code,
               "elapsed": round(time.time() - started, 2)}
        _cache_set(cache_key, out)
        return out
    except Exception as exc:
        return {"query": text_query, "engine": "Kimi", "items": [],
                "error": str(exc)[:200],
                "elapsed": round(time.time() - started, 2)}
