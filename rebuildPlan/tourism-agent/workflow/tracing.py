# -*- coding: utf-8 -*-
"""
运行追踪：每次问答落一份 `cache/runs/{run_id}.json`。

为什么要有这个：
  1. 答辩被问「这条结论哪来的」，可以按 run_id 把当时的计划、每节点耗时、token、答案原样调出来
  2. 前端"回放"只需要读这个文件，不用重跑模型（重跑一次要花钱，而且结果可能不一样）
  3. 出问题时能对比"同样的 query，昨天和今天差在哪"

刻意不做的事：不落 state 全量（findings 里带 sample_ids 够用），不落评论原文（隐私 + 体积）。
"""

import json
import time
from pathlib import Path

from config.settings import settings

RUNS_DIR = settings.cache_dir / "runs"

# 不进 json 的键（findings 保留，前端回放要用）
_SKIP = ()


def save_run(result: dict) -> Path:
    """把 run_tourism_analysis 的返回原样存一份，文件名就是 run_id。"""
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    stats = result.get("stats") or {}
    run_id = stats.get("run_id") or f"manual_{int(time.time())}"
    payload = {
        "run_id": run_id,
        "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        **{k: v for k, v in result.items() if k not in _SKIP},
    }
    path = RUNS_DIR / f"{run_id}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def list_runs(limit: int = 20) -> list[dict]:
    """按时间倒序列出历史运行（只读头部字段，不解析整个文件）。"""
    if not RUNS_DIR.exists():
        return []
    files = sorted(RUNS_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    out = []
    for p in files[:limit]:
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        stats = d.get("stats") or {}
        trace = d.get("trace") or []
        out.append({
            "run_id": d.get("run_id") or p.stem,
            "saved_at": d.get("saved_at", ""),
            "query": d.get("query", ""),
            "intent": d.get("intent", ""),
            "plan": " → ".join(d.get("plan") or []),
            "nodes": len(trace),
            "ms": sum(t.get("ms", 0) for t in trace),
            "tokens": (stats.get("token_usage") or {}).get("total_tokens", 0),
            "warnings": len(d.get("warnings") or []),
        })
    return out


def load_run(run_id: str) -> dict | None:
    path = RUNS_DIR / f"{run_id}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))