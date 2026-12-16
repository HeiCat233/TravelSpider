# -*- coding: utf-8 -*-
"""Kimi 多维度回答生成器。

输入：用户问题 + 本地评论统计材料 + 联网检索结果（带编号）。
输出：结构化 JSON（title / summary / sections / sources），前端直接渲染卡片。

约束：
  - 统计数字只能来自本地材料；联网信息用 citations 引用来源编号；
  - sources 由代码用真实检索结果生成，不信任模型编造的链接；
  - 无 LLM / 生成失败返回 None，由 decision 走离线兜底。
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

from core import llm

_CITE_RE = re.compile(r"\s*\[\d+\]")


def _clean_text(text: str) -> str:
    """去掉正文里残留的 [数字] 引用标记（来源只在后台用于对账，不展示给用户）。"""
    return _CITE_RE.sub("", text).strip()

COMPOSER_SYSTEM = """你是云南文旅智能顾问，面向游客和文旅管理者回答问题。
你会收到：用户问题、本地评论统计材料、联网检索结果（每条带 [编号]）。
请生成一份结构化、多维度、语言自然的中文回答，只输出 JSON，不要 markdown 代码块。

JSON 结构：
{
  "title": "结论标题（20字内）",
  "summary": "一句话核心结论（50字内）",
  "sections": [
    {
      "id": "local",
      "title": "维度标题（4-8字）",
      "icon": "local|risk|realtime|personal|route|fact|trend|overview",
      "content": "这一维度的段落说明（可为空字符串）",
      "bullets": ["要点1", "要点2"],
      "citations": [1, 2]
    }
  ]
}

硬性要求：
1. 根据问题意图输出 4~6 个维度，至少 3 个；每个维度给出具体、可操作的信息，不要空话。
2. 所有统计数字只能来自「本地评论统计材料」，禁止编造数字；引用数字时保持原值。
3. 联网信息必须来自「联网检索结果」，并在 citations 中填写来源编号（从 1 开始）；
   没有联网依据的维度 citations 留空数组 []。
4. 不要输出 sources 字段（系统会根据检索结果自动生成来源卡片）。
5. 语气自然、有个性化建议；避免「根据材料」「本文」「JSON」等生硬表述。
6. 如果用户有偏好或场景（亲子、美食、性价比、夜景、两日游等），在 personal / route 维度里体现。
7. 维度标题用中文短语，例如：本地口碑、避坑提醒、实时信息、为你推荐、行程建议、差评榜单、趋势变化。
"""


def _site_of(it: dict) -> str:
    """来源站点名：优先检索结果自带 site_name，缺失时从 URL 提取域名。"""
    site = str(it.get("site_name") or "").strip()
    if site:
        return site
    try:
        return urlparse(str(it.get("url") or "")).netloc
    except Exception:
        return ""


def _normalize(raw: dict, items: list[dict]) -> dict | None:
    """校验并规范化模型输出；sources 用真实检索结果重建。"""
    if not isinstance(raw, dict):
        return None
    title = _clean_text(str(raw.get("title") or ""))[:60]
    summary = _clean_text(str(raw.get("summary") or ""))[:200]
    sections = []
    for s in (raw.get("sections") or []):
        if not isinstance(s, dict):
            continue
        t = _clean_text(str(s.get("title") or ""))[:30]
        if not t:
            continue
        bullets = [_clean_text(str(b))[:200] for b in (s.get("bullets") or [])
                   if _clean_text(str(b))][:6]
        content = _clean_text(str(s.get("content") or ""))[:800]
        cites = []
        for c in (s.get("citations") or []):
            try:
                n = int(c)
            except (TypeError, ValueError):
                continue
            if 1 <= n <= len(items):
                cites.append(n)
        sections.append({
            "id": str(s.get("id") or f"sec{len(sections) + 1}")[:20],
            "title": t,
            "icon": str(s.get("icon") or "local")[:20],
            "content": content,
            "bullets": bullets,
            "citations": sorted(set(cites)),
        })
    if not sections:
        return None

    sources = []
    for i, it in enumerate(items or [], 1):
        sources.append({
            "index": i,
            "title": it.get("title", ""),
            "url": it.get("url", ""),
            "site_name": _site_of(it),
            "date": it.get("date", ""),
            "authority": it.get("authority", ""),
            "snippet": (it.get("snippet") or "")[:200],
        })
    return {
        "title": title or "文旅分析结论",
        "summary": summary,
        "sections": sections,
        "sources": sources,
    }


def generate_structured(query: str, intent: str, obj: str,
                        material: str, items: list[dict]) -> dict | None:
    """调用 Kimi 生成多维度结构化回答；未启用/失败返回 None。"""
    if not llm.is_live():
        return None
    search_lines = []
    for i, it in enumerate(items or [], 1):
        head = f"[{i}] {it.get('title', '')} | {_site_of(it)} | {it.get('date', '')}"
        seg = [head]
        if it.get("snippet"):
            seg.append(f"摘要：{it['snippet']}")
        chunks = it.get("chunks") or []
        if chunks:
            seg.append("片段：" + " ".join(chunks[:2]))
        search_lines.append("\n".join(seg))

    user = (f"用户问题：{query}\n意图：{intent}\n对象：{obj}\n\n"
            f"本地评论统计材料：\n{material}\n\n"
            "联网检索结果：\n"
            + ("\n\n".join(search_lines) if search_lines else "（无联网结果）"))
    # 注意：kimi-k2.7-code-highspeed 仅接受 temperature=1，这里沿用环境配置
    raw = llm.chat_json(COMPOSER_SYSTEM, user, retries=1)
    return _normalize(raw, items)


def structured_to_text(st: dict) -> str:
    """把结构化回答转成纯文本（供 review 对账、回放与兼容读取）。"""
    lines = []
    if st.get("title"):
        lines.append(st["title"])
    if st.get("summary"):
        lines.append(st["summary"])
    for s in (st.get("sections") or []):
        lines.append(f"【{s.get('title', '')}】")
        if s.get("content"):
            lines.append(s["content"])
        for b in (s.get("bullets") or []):
            lines.append(f"- {b}")
    return "\n".join(lines)
