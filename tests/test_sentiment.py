"""情感分析测试：20 条人工标注，准确率不低于 0.75。"""

from __future__ import annotations

import pytest

from processing.sentiment import analyze, label_text, score_text

CASES = [
    ("景色非常壮观，值得一去。", "positive"),
    ("服务态度很好，房间也干净，下次还来。", "positive"),
    ("米线很好吃，价格实惠。", "positive"),
    ("海鸥很多，拍照很出片，非常开心。", "positive"),
    ("交通方便，环境优美，体验不错。", "positive"),
    ("讲解很专业，孩子听得很投入。", "positive"),
    ("性价比高，强烈推荐。", "positive"),
    ("日落的时候特别美，难忘。", "positive"),
    ("排队排了两个小时，体验很差。", "negative"),
    ("门票太贵了，不值这个价。", "negative"),
    ("房间很脏，还有异味，太失望了。", "negative"),
    ("服务态度冷漠，问路都没人理。", "negative"),
    ("人太多太挤，完全没心情玩。", "negative"),
    ("名不副实，网上图片骗人。", "negative"),
    ("东西难吃，还宰客，后悔来了。", "negative"),
    ("设施破旧，指示牌也不清楚。", "negative"),
    ("今天下雨，在酒店休息。", "neutral"),
    ("从火车站坐地铁大约四十分钟。", "neutral"),
    ("景区八点开门，五点关门。", "neutral"),
    ("门票五十元，学生证可以半价。", "neutral"),
]


def test_accuracy_above_threshold():
    correct = sum(1 for text, label in CASES if label_text(text) == label)
    accuracy = correct / len(CASES)
    assert accuracy >= 0.75, f"准确率 {accuracy:.2%} 低于阈值"


def test_negation_flips_polarity():
    assert score_text("不好") < 0
    assert score_text("不差") > score_text("差")


def test_degree_adverb_amplifies():
    assert abs(score_text("非常漂亮")) >= abs(score_text("漂亮"))


def test_multi_char_negation_tokens():
    """jieba 会把「不怎么」「不差」合成一个 token，必须能识别。"""
    assert label_text("不怎么好") == "negative"
    assert label_text("不是不好") == "positive"
    assert label_text("不差") == "positive"


def test_degree_fused_token():
    """「太差」「太棒了」被合成单个 token 时，仍要能拆出极性。"""
    assert label_text("太差了") == "negative"
    assert label_text("太棒了") == "positive"


def test_empty_text_is_neutral():
    result = analyze("")
    assert result.label == "neutral"
    assert result.score == 0.0


def test_score_within_range():
    for text, _ in CASES:
        assert -1.0 <= score_text(text) <= 1.0
