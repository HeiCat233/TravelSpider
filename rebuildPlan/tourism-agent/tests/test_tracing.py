# -*- coding: utf-8 -*-
"""运行追踪测试：轨迹文件是答辩回放的唯一依据，写坏了等于把证据弄丢。"""

import json

import workflow.tracing as tracing


def _fake_result(run_id="abc123"):
    return {
        "query": "昆明站片区酒店的卫生问题多吗",
        "answer": "在昆明站片区酒店，卫生问题……",
        "intent": "single_object",
        "plan": ["issue", "decision"],
        "stats": {"run_id": run_id, "elapsed": 3.2,
                  "token_usage": {"calls": 2, "total_tokens": 430}},
        "evidence_reviews": [{"review_id": "H00001", "snippet": "卫生差"}],
        "warnings": [],
        "trace": [{"node": "supervisor", "ok": True, "ms": 1500},
                  {"node": "issue", "ok": True, "ms": 20}],
        "findings": [],
    }


def test_save_run_writes_file_named_by_run_id(tmp_path, monkeypatch):
    monkeypatch.setattr(tracing, "RUNS_DIR", tmp_path)
    path = tracing.save_run(_fake_result())
    assert path.exists()
    assert path.name == "abc123.json"

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["run_id"] == "abc123"
    assert data["saved_at"]                       # 必须带落盘时间，便于排序
    assert data["query"].startswith("昆明站")


def test_load_run_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(tracing, "RUNS_DIR", tmp_path)
    tracing.save_run(_fake_result())
    d = tracing.load_run("abc123")
    assert d["answer"].startswith("在昆明站")
    assert d["trace"][0]["ms"] == 1500


def test_load_missing_run_returns_none(tmp_path, monkeypatch):
    monkeypatch.setattr(tracing, "RUNS_DIR", tmp_path)
    assert tracing.load_run("nope") is None


def test_list_runs_summarizes(tmp_path, monkeypatch):
    monkeypatch.setattr(tracing, "RUNS_DIR", tmp_path)
    tracing.save_run(_fake_result("r1"))
    tracing.save_run(_fake_result("r2"))

    rows = tracing.list_runs(limit=10)
    assert len(rows) == 2
    row = rows[0]
    assert row["run_id"] in ("r1", "r2")
    assert row["nodes"] == 2                       # 节点数 = trace 长度
    assert row["ms"] == 1520                       # 毫秒是每节点求和
    assert row["tokens"] == 430
    assert row["plan"] == "issue → decision"


def test_list_runs_empty_when_no_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(tracing, "RUNS_DIR", tmp_path / "missing")
    assert tracing.list_runs() == []