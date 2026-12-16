# -*- coding: utf-8 -*-
"""
SSE 事件契约（协议 v1）。

前后端唯一约定：后端逐条推 dict，前端只认这 8 种 type。
以前字段靠"两边都记得"对齐，缺一个 round 前端就白屏，所以这里用 pydantic 钉死，
并发/推送前统一过一遍 validate_event()，缺字段当场报错而不是等前端表现异常。

事件顺序（正常路径）：
    start → plan? → (thinking → tool_call → tool_result)* → answer → done
异常路径：
    start → error → done
"""

from typing import Any, Literal, Optional, Union

from pydantic import BaseModel, Field

PROTOCOL = "v1"


class _Base(BaseModel):
    type: str
    protocol: str = PROTOCOL


class StartEvent(_Base):
    type: Literal["start"] = "start"
    mode: Literal["live", "mock"] = "live"
    model: str = ""


class PlanEvent(_Base):
    type: Literal["plan"] = "plan"
    round: int = Field(ge=1)
    text: str = ""


class ThinkingEvent(_Base):
    type: Literal["thinking"] = "thinking"
    round: int = Field(ge=1)
    node: str = ""
    text: str = ""


class ToolCallEvent(_Base):
    type: Literal["tool_call"] = "tool_call"
    round: int = Field(ge=1)
    tool: str
    args: dict = Field(default_factory=dict)


class ToolResultEvent(_Base):
    type: Literal["tool_result"] = "tool_result"
    round: int = Field(ge=1)
    tool: str
    result: Any = None


class AnswerEvent(_Base):
    type: Literal["answer"] = "answer"
    round: int = Field(ge=1)
    content: str = ""
    structured: Optional[dict] = None


class SearchEvent(_Base):
    type: Literal["search"] = "search"
    round: int = Field(ge=1)
    queries: list[str] = Field(default_factory=list)
    hits: int = 0
    elapsed: float = 0.0
    error: str = ""


class DoneStats(BaseModel):
    llm_calls: int = 0
    tool_calls: int = 0
    tokens: int = 0
    elapsed: float = 0.0
    intent: Optional[str] = None
    plan: list[str] = Field(default_factory=list)
    run_id: str = ""


class DoneEvent(_Base):
    type: Literal["done"] = "done"
    stats: DoneStats = Field(default_factory=DoneStats)


class ErrorEvent(_Base):
    type: Literal["error"] = "error"
    message: str = ""


Event = Union[StartEvent, PlanEvent, ThinkingEvent, ToolCallEvent,
              ToolResultEvent, SearchEvent, AnswerEvent, DoneEvent, ErrorEvent]

_MODELS = {m.model_fields["type"].default: m for m in
           (StartEvent, PlanEvent, ThinkingEvent, ToolCallEvent,
            ToolResultEvent, SearchEvent, AnswerEvent, DoneEvent, ErrorEvent)}


def validate_event(ev: dict) -> dict:
    """校验一条事件，返回补齐 protocol 后的 dict；不合法直接抛 ValidationError。"""
    model = _MODELS.get(ev.get("type"))
    if model is None:
        raise ValueError(f"未知事件类型：{ev.get('type')}")
    return model(**ev).model_dump()


def is_done(ev: dict) -> bool:
    return ev.get("type") == "done"
