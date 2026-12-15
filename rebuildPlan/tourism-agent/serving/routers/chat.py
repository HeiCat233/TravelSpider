# -*- coding: utf-8 -*-
"""问答路由：POST /api/chat/stream（SSE）。

两条链路可切换，配合实验二（单模型 vs 多智能体）：
    WEB_MODE=graph      走 LangGraph 多智能体（默认）
    WEB_MODE=baseline   走单模型工具循环（对照组）
"""

import os

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from serving.sse import sse_stream

router = APIRouter()


class AskRequest(BaseModel):
    question: str


def _stream_fn():
    if os.getenv("WEB_MODE", "graph") == "baseline":
        from serving.baseline import stream_agent
    else:
        from serving.bridge import stream_agent
    return stream_agent


@router.post("/api/chat/stream")
def api_chat_stream(req: AskRequest):
    stream_agent = _stream_fn()
    return StreamingResponse(
        sse_stream(stream_agent(req.question.strip())),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )