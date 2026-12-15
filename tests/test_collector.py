"""采集层测试：解析器纯函数 + 失败来源必须零行。"""

from __future__ import annotations

import pytest

from collector.models import STATUS_BLOCKED, STATUS_OK, Review, SourceResult
from collector.parsers import parse_ctrip, parse_dianping, parse_maigoo, parse_qyer
from collector.scheduler import PriorityQueue, Task


def test_qyer_parser(qyer_html):
    rows = parse_qyer(qyer_html)
    assert len(rows) == 2
    first = rows[0]
    assert first.poi_name == "滇池"
    assert first.poi_id == "101"
    assert first.rating == pytest.approx(4.2)
    assert first.source == "qyer-list"
    assert "高原明珠" in first.text


def test_maigoo_parser(maigoo_html):
    rows = parse_maigoo(maigoo_html)
    assert len(rows) == 2
    assert rows[0].poi_name == "云南石林"
    # 91.9 / 20 = 4.595
    assert rows[0].rating == pytest.approx(4.6, abs=0.01)
    assert rows[0].poi_id == "mg-001"


def test_ctrip_list_parser(ctrip_list_html):
    rows = parse_ctrip(ctrip_list_html)
    assert len(rows) == 2
    assert rows[0].poi_name == "石林风景区"
    assert rows[0].rating == pytest.approx(4.7)
    assert rows[0].source == "ctrip-list"


def test_ctrip_comment_parser(ctrip_comment_html):
    rows = parse_ctrip(ctrip_comment_html)
    assert len(rows) == 2
    assert rows[0].source == "ctrip-comment"
    assert rows[0].date == "2024-05-01"
    assert rows[1].rating == pytest.approx(3.0)


def test_dianping_parser_handles_font_obfuscation(dianping_html):
    rows = parse_dianping(dianping_html)
    assert len(rows) == 1
    # 私用区字符无法转成数字，必须置空而不是瞎猜
    assert rows[0].rating is None
    assert rows[0].date == "2024-03-08"


def test_parser_returns_empty_on_shell_page():
    shell = "<html><body><div id='app'></div><script src='bundle.js'></script></body></html>"
    assert parse_ctrip(shell) == []
    assert parse_qyer(shell) == []
    assert parse_maigoo(shell) == []
    assert parse_dianping(shell) == []


def test_failed_source_must_not_carry_rows():
    review = Review(
        review_id="x",
        poi_id="p",
        poi_name="滇池",
        city="昆明",
        district="",
        category="景点",
        rating=4.0,
        text="很好",
        date="",
        source="t",
        crawl_ts="",
        url="",
    )
    with pytest.raises(ValueError):
        SourceResult(source="ctrip", status=STATUS_BLOCKED, rows=[review])

    ok = SourceResult(source="ctrip", status=STATUS_OK, rows=[review])
    assert len(ok.rows) == 1


def test_priority_queue_orders_by_priority():
    queue = PriorityQueue()
    queue.push(Task(priority=2, url="c", source="s"))
    queue.push(Task(priority=0, url="a", source="s"))
    queue.push(Task(priority=1, url="b", source="s"))
    assert [queue.pop().url for _ in range(3)] == ["a", "b", "c"]


def test_priority_queue_empty_raises():
    with pytest.raises(IndexError):
        PriorityQueue().pop()
