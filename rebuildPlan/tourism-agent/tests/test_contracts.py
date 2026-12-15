# -*- coding: utf-8 -*-
"""契约测试：数据模型与事件协议不允许"差不多就行"。"""

import pytest
from pydantic import ValidationError

from contracts.events import validate_event
from tourmind.schema import AspectItem, Review, ReviewAnalysis


def test_aspect_enum_rejects_free_text():
    """方面是定长枚举，模型自造「房间卫生」这种写法必须被拒。"""
    with pytest.raises(ValidationError):
        AspectItem(aspect="房间", opinion="小", sentiment="negative", evidence="房间小")


def test_aspect_valid_item():
    a = AspectItem(aspect="设施", opinion="空调坏", sentiment="negative", evidence="空调坏了")
    assert a.aspect == "设施"
    assert a.sentiment == "negative"


def test_review_requires_text():
    with pytest.raises(ValidationError):
        Review(review_id="C1")


def test_evidence_hits_only_counts_substring():
    """证据必须能在原文命中，改写过的片段不算命中。"""
    a = ReviewAnalysis(review_id="C1", aspects=[
        AspectItem(aspect="服务", opinion="冷漠", sentiment="negative", evidence="前台爱答不理"),
        AspectItem(aspect="卫生", opinion="脏", sentiment="negative", evidence="毛巾很脏"),
    ])
    hit, total = a.evidence_hits("前台爱答不理，毛巾有污渍")
    assert (hit, total) == (1, 2)


def test_event_adds_protocol():
    ev = validate_event({"type": "plan", "round": 1, "text": "意图：issue"})
    assert ev["protocol"] == "v1"
    assert ev["round"] == 1


def test_event_rejects_bad_round():
    with pytest.raises(ValidationError):
        validate_event({"type": "plan", "round": 0, "text": "x"})


def test_event_rejects_unknown_type():
    with pytest.raises(ValueError):
        validate_event({"type": "nonsense"})


def test_done_event_fills_defaults():
    ev = validate_event({"type": "done", "stats": {"tokens": 10}})
    assert ev["stats"]["tokens"] == 10
    assert ev["stats"]["plan"] == []
    assert ev["stats"]["run_id"] == ""