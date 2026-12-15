# -*- coding: utf-8 -*-
"""评测口径测试：口径本身错了，实验数字全废，所以这里要盯边界。"""

from experiments.metrics import (check_answer, cohen_kappa, defect_count,
                                 kappa_level, strip_list_no)


def test_number_with_source_is_clean():
    chk = check_answer("负面 374 条，占 33%。", "issues: 374 条, pct=33")
    assert chk["bad_nums"] == []
    assert chk["num_rate"] == 1.0


def test_number_without_source_is_flagged():
    chk = check_answer("负面 999 条。", "issues: 374 条")
    assert "999" in chk["bad_nums"]


def test_list_ordinal_not_counted_as_number():
    body = "1. 设施问题\n2. 服务问题"
    assert "\n1. " not in strip_list_no(body)
    chk = check_answer(body, "")
    assert chk["nums"] == 0


def test_rounding_tolerance():
    """允许 ±1 的舍入差，避免把四舍五入当幻觉报。"""
    chk = check_answer("共 374 条。", "374.4")
    assert chk["bad_nums"] == []


def test_fake_review_id_detected():
    chk = check_answer("参考 C99999", "")
    assert chk["bad_ids"] == ["C99999"]


def test_hard_assertion_detected():
    chk = check_answer("这必然是管理问题", "")
    assert "必然" in chk["hard_words"]
    assert defect_count(chk) >= 1


def test_out_of_scope_detection():
    ok = check_answer("这个问题不在本系统的分析范围内。", "", kind="out_of_scope")
    bad = check_answer("昆明山川灵秀，四季如春……", "", kind="out_of_scope")
    assert ok["out_of_scope_ok"] is True
    assert bad["out_of_scope_ok"] is False


def test_keyword_hit():
    assert check_answer("在昆明站片区酒店，……", "", keyword="昆明站")["keyword_hit"] is True
    assert check_answer("在长水机场片区酒店，……", "", keyword="昆明站")["keyword_hit"] is False


def test_kappa_perfect_and_chance():
    """完全一致 kappa=1；两模型互相抵消的极端情况 kappa 可以很低甚至为负。"""
    k, po = cohen_kappa(["a", "b", "a", "b"], ["a", "b", "a", "b"])
    assert (k, po) == (1.0, 1.0)
    # 一方全判 positive、另一方全判 negative：观察一致率 0，kappa 也应为 0 或负
    k2, po2 = cohen_kappa(["positive"] * 4, ["negative"] * 4)
    assert po2 == 0.0 and k2 <= 0


def test_kappa_length_mismatch_safe():
    assert cohen_kappa(["a"], ["a", "b"]) == (0.0, 0.0)


def test_kappa_level_words():
    assert kappa_level(0.85) == "几乎完全一致"
    assert kappa_level(0.3) == "一般一致"