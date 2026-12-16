# -*- coding: utf-8 -*-
"""
把 LangGraph 工作流接到 Web 前端（SSE 推送）。

前端认的事件协议（协议版本 v1，见 `contracts/events.py`）：
    start / plan / thinking / tool_call / tool_result / answer / done / error

区别在于：baseline 是"模型自己决定调哪个工具"的自由循环，
这里是"图上固定的节点"，所以每一轮的事件其实是**节点执行**。
这也正是实验二要对比的两种范式：

    serving/baseline.py  单模型 + 工具调用循环（基线）
    serving/bridge.py    多智能体 + 固定图（本文方案）
"""

import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from contracts.events import validate_event          # noqa: E402
from core import llm                                 # noqa: E402
from workflow.entry import GRAPH                     # noqa: E402
from workflow.state import initial_state             # noqa: E402
from workflow.tracing import save_run                # noqa: E402

NODE_LABEL = {
    "supervisor": "总控：识别意图、拆解任务",
    "sentiment": "情感分析 Agent：方面级抽取",
    "issue": "问题挖掘 Agent：负面方面排行",
    "trend": "趋势分析 Agent：月度变化与预警",
    "websearch": "联网检索 Agent：Kimi 联网搜索",
    "decision": "决策建议 Agent：生成结论",
    "review": "审核节点：数字对账与措辞校验",
    "compose": "组装输出",
}


def _summarize(node: str, update: dict) -> dict:
    """只把前端要展示的字段挑出来，别把整个 state 塞过去。"""
    def finding():
        return next((x for x in (update.get("findings") or [])
                     if x.get("node") == node), {})

    if node == "supervisor":
        return {"intent": update.get("intent"), "plan": update.get("plan"),
                "object": (update.get("filters") or {}).get("object_name")}
    if node == "sentiment":
        f = finding()
        return {k: f.get(k) for k in ("analyzed", "engine", "negative_aspects",
                                      "aspects_per_review") if k in f}
    if node == "issue":
        f = finding()
        issues = f.get("issues") or []
        return {"group_by": f.get("group_by"),
                "issues": [{"aspect": i["aspect"], "count": i["count"]}
                           for i in issues[:5]],
                "sample_ids": (issues[0].get("sample_ids") if issues else [])[:3]}
    if node == "trend":
        f = finding()
        return {k: f.get(k) for k in ("recent_3m_avg", "prior_avg",
                                      "change_pct", "alert") if k in f}
    if node == "websearch":
        f = finding()
        items = f.get("items") or []
        return {"query": f.get("query"), "queries": f.get("queries") or [],
                "engine": f.get("engine"), "hits": len(items),
                "elapsed": f.get("elapsed"),
                "titles": [i.get("title", "")[:40] for i in items[:3]]}
    if node == "decision":
        f = finding()
        return {"length": len(update.get("answer") or ""),
                "level": f.get("level")}
    if node == "review":
        return {"warnings": update.get("warnings") or []}
    return {}


def stream_agent(question: str):
    """逐个节点推送事件，最后给完整答案。round 对应前端的第 N 步。"""
    t0 = time.time()
    run_id = uuid.uuid4().hex[:12]
    llm.reset_usage()
    mode = "live" if llm.is_live() else "mock"
    yield validate_event({"type": "start", "mode": mode, "model": llm.model_name()})

    state = initial_state(question)
    last_trace_len = 0
    final = None
    rnd = 0

    try:
        for snapshot in GRAPH.stream(state, stream_mode="values"):
            final = snapshot
            trace = snapshot.get("trace") or []
            if len(trace) <= last_trace_len:
                continue
            entry = trace[-1]
            last_trace_len = len(trace)
            node = entry.get("node")
            rnd += 1
            label = NODE_LABEL.get(node, node)

            if node == "supervisor":
                yield validate_event({"type": "plan", "round": rnd,
                                      "text": f"意图：{snapshot.get('intent')}；"
                                              f"计划：{' → '.join(snapshot.get('plan') or [])}"})

            yield validate_event({"type": "thinking", "round": rnd, "node": node, "text": label})
            yield validate_event({"type": "tool_call", "round": rnd, "tool": node,
                                  "args": {"节点": label, "耗时ms": entry.get("ms")}})
            yield validate_event({"type": "tool_result", "round": rnd, "tool": node,
                                  "result": _summarize(node, snapshot)})
            if node == "websearch":
                wf = next((x for x in (snapshot.get("findings") or [])
                           if x.get("node") == "websearch"), {})
                yield validate_event({
                    "type": "search", "round": rnd,
                    "queries": wf.get("queries") or [],
                    "hits": len(wf.get("items") or []),
                    "elapsed": float(wf.get("elapsed") or 0),
                    "error": wf.get("error") or "",
                })

    except Exception as exc:
        yield validate_event({"type": "error", "message": f"工作流执行失败：{str(exc)[:200]}"})
        return

    if final is None:
        yield validate_event({"type": "error", "message": "工作流没有返回状态"})
        return

    yield validate_event({"type": "answer", "round": max(rnd, 1),
                          "content": final.get("answer", ""),
                          "structured": final.get("structured") or None})

    if final.get("warnings"):
        yield validate_event({"type": "tool_result", "round": max(rnd, 1), "tool": "审核提示",
                              "result": {"warnings": final["warnings"]}})

    usage = llm.usage()
    try:
        save_run({
            "query": question,
            "answer": final.get("answer", ""),
            "intent": final.get("intent", ""),
            "plan": final.get("plan", []),
            "stats": {**(final.get("stats") or {}), "run_id": run_id,
                      "elapsed": round(time.time() - t0, 2)},
            "evidence_reviews": final.get("evidence_reviews", []),
            "warnings": final.get("warnings", []),
            "trace": final.get("trace", []),
            "findings": final.get("findings", []),
        })
    except Exception:
        pass  # 落盘失败不能影响 SSE 推完

    yield validate_event({"type": "done",
                          "stats": {"llm_calls": usage.get("calls", 0),
                                    "tool_calls": len(final.get("trace") or []),
                                    "tokens": usage.get("total_tokens", 0),
                                    "elapsed": round(time.time() - t0, 1),
                                    "intent": final.get("intent"),
                                    "plan": final.get("plan") or [],
                                    "run_id": run_id}})
