# -*- coding: utf-8 -*-
"""联网检索服务（Bing 只读摘要）。

课程演示定位：只对「门票 / 开放时间 / 交通」这类本地评论数据回答不了的事实型
问题补充公开网页信息，不把结果写回本地统计，也不做二次抓取。

坑位记录：
  - Windows 注册表级代理会中断 TLS，Session.trust_env = False 直连；
  - 不装 bs4，Bing 的 b_algo 结果块用正则解析，结构变化时返回空列表而不是报错。
"""

import base64
import html as _html
import re
import time

import requests

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

_BLOCK = re.compile(r'<li class="b_algo".*?</li>', re.S)
_TITLE = re.compile(r'<h2[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.S)
_SNIPPET = re.compile(r'<p[^>]*>(.*?)</p>', re.S)
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def _clean(s: str) -> str:
    s = _TAG.sub("", s or "")
    s = _html.unescape(s).replace("\u2002", " ")
    return _WS.sub(" ", s).strip()


def _real_url(href: str) -> str:
    """Bing 结果常包一层 /ck/a?...&u=a1<base64>，还原真实 URL。"""
    m = re.search(r"[?&]u=a1([^&]+)", href)
    if not m:
        return href
    raw = m.group(1)
    raw += "=" * (-len(raw) % 4)
    try:
        url = base64.urlsafe_b64decode(raw).decode("utf-8", "ignore")
        return url or href
    except Exception:
        return href


def _parse(html: str, limit: int) -> list[dict]:
    items = []
    for block in _BLOCK.findall(html):
        if len(items) >= limit:
            break
        h = _TITLE.search(block)
        if not h:
            continue
        title = _clean(h.group(2))
        if not title:
            continue
        snip = _SNIPPET.search(block)
        items.append({
            "title": title[:120],
            "url": _real_url(h.group(1))[:200],
            "snippet": (_clean(snip.group(1)) if snip else "")[:300],
        })
    return items


def bing_search(query: str, limit: int = 3, timeout: float = 8.0) -> dict:
    """查 Bing 并返回 {query, engine, items, elapsed}；失败不抛异常。"""
    started = time.time()
    session = requests.Session()
    session.trust_env = False        # 绕开系统代理（会中断 TLS）
    try:
        resp = session.get(
            "https://www.bing.com/search",
            params={"q": query, "mkt": "zh-CN", "setlang": "zh-CN"},
            headers={"User-Agent": UA,
                     "Accept-Language": "zh-CN,zh;q=0.9",
                     "Accept": "text/html"},
            timeout=timeout,
        )
        resp.raise_for_status()
        return {"query": query, "engine": "Bing",
                "items": _parse(resp.text, limit),
                "http": resp.status_code,
                "elapsed": round(time.time() - started, 2)}
    except Exception as exc:
        return {"query": query, "engine": "Bing", "items": [],
                "error": str(exc)[:160],
                "elapsed": round(time.time() - started, 2)}
