# -*- coding: utf-8 -*-
"""
对外唯一入口：run_tourism_analysis(query)。

返回结构（已和平台侧对齐，不要随意增删字段）：
    query / answer / intent / plan / stats / evidence_reviews / warnings / trace / findings
"""

import time
import uuid

from workflow.graph import build_graph
from workflow.state import initial_state
from workflow.tracing import save_run

GRAPH = build_graph()


def run_tourism_analysis(query: str, graph=None, trace_to_disk: bool = True) -> dict:
    """
    graph 参数供实验三换消融图用，正常调用不传。
    trace_to_disk=False 时跳过落盘（跑实验时用，否则 runs/ 会被实验数据淹没）。
    """
    g = graph or GRAPH
    run_id = uuid.uuid4().hex[:12]
    t0 = time.time()
    final = g.invoke(initial_state(query))
    stats = dict(final.get("stats") or {})
    stats["run_id"] = run_id
    stats["elapsed"] = round(time.time() - t0, 2)
    result = {
        "query": query,
        "answer": final.get("answer", ""),
        "intent": final.get("intent", ""),
        "plan": final.get("plan", []),
        "stats": stats,
        "evidence_reviews": final.get("evidence_reviews", []),
        "warnings": final.get("warnings", []),
        "trace": final.get("trace", []),
        "findings": final.get("findings", []),
    }
    if trace_to_disk:
        try:
            save_run(result)
        except Exception:
            # 落盘失败不影响回答，前端不该因为写不进去而看不到答案
            pass
    return result