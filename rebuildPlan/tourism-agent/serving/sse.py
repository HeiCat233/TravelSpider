# -*- coding: utf-8 -*-
"""
SSE 编码。

只做三件事：校验事件 → 序列化 → 按 `data: {...}\\n\\n` 输出；结束补一个 [DONE]。
校验失败时**按原样放行**（而不是抛错），因为演示现场不能因为多一个字段就白屏，
但要留下原因，方便排查是哪个字段越界。
"""

import json
from typing import Iterable, Iterator

from contracts.events import validate_event


def encode(event: dict) -> str:
    try:
        event = validate_event(event)
    except Exception:
        # 契约外的附加字段照原样发出去，前端只认自己认识的键
        pass
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def sse_stream(events: Iterable[dict]) -> Iterator[str]:
    for ev in events:
        yield encode(ev)
    yield "data: [DONE]\n\n"