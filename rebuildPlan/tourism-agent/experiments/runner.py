# -*- coding: utf-8 -*-
"""
实验执行器的公共部分：跑批记账 + 结果快照。

每次实验都往 results/ 写一份 {exp}_{时间戳}.json，内容包含：
    meta   模型名 / 事件协议版本 / 时间 / token 总量 / 运行耗时
    rows   逐条记录
    summary 汇总（各实验自己算）

为什么必须落 json：报告里的数字要能追到一次具体运行，
答辩被问"这个 2.9s 什么时候跑的"能直接翻出来。
"""

import json
import platform
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import settings   # noqa: E402

RESULTS = settings.results_dir


def new_run_id() -> str:
    return time.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]


def meta() -> dict:
    return {
        "run_id": new_run_id(),
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "model": settings.model,
        "is_live": settings.is_live,
        "event_protocol": settings.event_protocol,
        "rule_version": settings.rule_version,
        "prompt_version": settings.prompt_version,
        "python": platform.python_version(),
    }


def save_result(exp: str, rows: list[dict], summary: dict | None = None,
                extra: dict | None = None) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    m = meta()
    payload = {"exp": exp, "meta": m, "summary": summary or {}, "rows": rows,
               "extra": extra or {}}
    path = RESULTS / f"{exp}_{m['run_id']}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    latest = RESULTS / f"{exp}_latest.json"
    latest.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_latest(exp: str) -> dict | None:
    p = RESULTS / f"{exp}_latest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None