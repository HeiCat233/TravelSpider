# -*- coding: utf-8 -*-
"""问题挖掘节点：负面方面排行，或按对象分组看哪个片区最集中。"""

from config.settings import settings
from data_layer import get_repository
from workflow.nodes.base import safe


@safe("issue")
def issue_node(state):
    obj = (state.get("filters") or {}).get("object_name")
    # 只有"没指定对象 + 问哪个片区"时才按对象分组；指定了对象就按方面分组
    query = state.get("query", "")
    group_by = ("object" if (obj is None and ("片区" in query or "哪个" in query or "哪些" in query))
                else "aspect")
    data = get_repository().mine_issues(
        object_name=obj, top_k=settings.issue_top_k, group_by=group_by)
    return {"findings": [{"node": "issue", **data}]}
