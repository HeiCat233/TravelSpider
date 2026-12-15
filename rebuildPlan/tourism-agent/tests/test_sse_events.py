# -*- coding: utf-8 -*-
"""SSE 事件测试：顺序与必填字段。

前端全靠 ev.round 定位节点，缺一次就白屏，所以这里把顺序也钉住。
"""

import pytest
from pydantic import ValidationError

from contracts.events import validate_event

OK_SEQUENCE = ["start", "plan", "thinking", "tool_call", "tool_result",
               "answer", "done"]


def test_normal_sequence_validates():
    events = [
        {"type": "start", "mode": "live", "model": "qwen-plus"},
        {"type": "plan", "round": 1, "text": "意图：issue"},
        {"type": "thinking", "round": 1, "node": "supervisor"},
        {"type": "tool_call", "round": 1, "tool": "supervisor", "args": {}},
        {"type": "tool_result", "round": 1, "tool": "supervisor", "result": {}},
        {"type": "answer", "round": 1, "content": "答案"},
        {"type": "done", "stats": {"llm_calls": 2, "tokens": 500}},
    ]
    got = [validate_event(e)["type"] for e in events]
    assert got == OK_SEQUENCE


def test_round_missing_is_rejected():
    with pytest.raises(ValidationError):
        validate_event({"type": "tool_call", "tool": "issue"})


def test_answer_requires_content_field_default():
    ev = validate_event({"type": "answer", "round": 3})
    assert ev["content"] == ""


def test_error_event():
    ev = validate_event({"type": "error", "message": "模型调用失败"})
    assert ev["type"] == "error"


def test_stats_fields_are_typed():
    ev = validate_event({"type": "done", "stats": {"llm_calls": "3"}})
    assert ev["stats"]["llm_calls"] == 3


def test_protocol_is_stamped_on_every_event():
    for e in ({"type": "start"}, {"type": "plan", "round": 1},
              {"type": "done", "stats": {}}):
        assert validate_event(e)["protocol"] == "v1"