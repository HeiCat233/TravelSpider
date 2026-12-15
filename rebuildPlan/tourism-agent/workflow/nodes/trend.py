# -*- coding: utf-8 -*-
"""趋势节点：按月负面序列 + 近三月均值 + 变化率 + 预警判定（阈值来自 config）。"""

from data_layer import get_repository
from workflow.nodes.base import safe


@safe("trend")
def trend_node(state):
    obj = (state.get("filters") or {}).get("object_name")
    data = get_repository().analyze_trends(object_name=obj)
    return {"findings": [{"node": "trend", **data}]}