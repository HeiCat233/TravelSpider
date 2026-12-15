# -*- coding: utf-8 -*-
"""
组装节点：回填证据、汇总 stats、按契约校验 findings。

为什么在这里校验：findings 是节点之间唯一的数据通道，原来靠 `.get("node")` 认领，
字段缺失时静默拿到 `{}`，前端显示一对空括号。现在写入前统一过一遍 payload 模型，
不合规就记 warning，不阻断（演示优先）。
"""

from config.settings import settings
from contracts.enums import RULE_VERSION
from contracts.node_payloads import check_findings
from core import llm
from data_layer import get_repository
from workflow.nodes.base import safe


@safe("compose")
def compose_node(state):
    obj = (state.get("filters") or {}).get("object_name")
    repo = get_repository()

    ids = []
    for f in state.get("findings", []):
        for it in f.get("issues", []) or []:
            ids.extend((it.get("sample_ids") or [])[:2])
    ids = list(dict.fromkeys(ids))[:6]

    evidence = []
    if ids:
        rows = {r["review_id"]: r for r in repo.query_reviews(object_name=obj, limit=5000)}
        for rid in ids:
            r = rows.get(rid)
            if r:
                evidence.append({
                    "review_id": rid,
                    "object_name": r.get("object_name", ""),
                    "comment_date": r.get("comment_date", ""),
                    "snippet": (r.get("text") or "")[:80],
                })

    findings = state.get("findings") or []
    bad = check_findings(findings)

    stats = {"intent": state.get("intent"), "object": obj,
             "plan": state.get("plan"), "used_llm": llm.is_live(),
             "token_usage": llm.usage(),
             "event_protocol": settings.event_protocol,
             "rule_version": RULE_VERSION}

    out = {"stats": stats, "evidence_reviews": evidence}
    if bad:
        out["warnings"] = [f"节点输出不合契约：{'、'.join(bad)}（字段可能缺失）"]
    return out