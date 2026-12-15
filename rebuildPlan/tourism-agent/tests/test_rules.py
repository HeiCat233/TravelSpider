# -*- coding: utf-8 -*-
"""规则层测试：分句、否定、方面命中、整体反推。"""

from tourmind.absa.sentiment import (aspects_in, overall_of, polarity_of,
                                     split_sentences)


def test_split_handles_halfwidth_comma():
    """语料用半角逗号，之前整段挤成一句导致方面全归一个分句。"""
    parts = split_sentences("房间小,卫生差!还行")
    assert parts == ["房间小", "卫生差", "还行"]


def test_split_keeps_chinese_comma():
    assert split_sentences("房间很大，早餐不错。") == ["房间很大", "早餐不错"]


def test_negation_flips_positive_word():
    """「不干净」不能被算成正面。"""
    assert polarity_of("床单不干净") == "negative"


def test_plain_positive():
    assert polarity_of("房间很安静") == "positive"


def test_no_signal_falls_back():
    assert polarity_of("下午三点到店", fallback="neutral") == "neutral"


def test_aspects_in_hits_service():
    assert "服务" in aspects_in("前台态度冷漠，问三句答一句")


def test_aspects_in_can_return_multiple():
    hits = aspects_in("空调坏了，卫生间也脏")
    assert "设施" in hits and "卫生" in hits


def test_overall_of_by_count():
    aspects = [{"sentiment": "negative"}, {"sentiment": "negative"}, {"sentiment": "positive"}]
    assert overall_of(aspects) == "negative"
    assert overall_of([{"sentiment": "positive"}]) == "positive"
    assert overall_of([]) == "neutral"