"""导入器测试：缺列报错、正常映射。"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from collector.importer import ImportError_, import_dataset, load_table, validate_columns


@pytest.fixture
def sample_csv(tmp_path: Path) -> Path:
    path = tmp_path / "reviews.csv"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["id", "shop_id", "shop_name", "score", "comment", "time"])
        writer.writerow(["1", "s1", "滇池", "4.5", "风景很好，海鸥很多", "2024-05-01"])
        writer.writerow(["2", "s1", "滇池", "3.0", "人太多了，排队很久", "2024-06-02"])
        writer.writerow(["3", "s2", "石林", "5.0", "", "2024-07-03"])
    return path


def test_load_table(sample_csv):
    df = load_table(sample_csv)
    assert len(df) == 3
    assert "comment" in df.columns


def test_import_maps_and_skips_empty(sample_csv, tmp_path, monkeypatch):
    # 把输出目录指到临时目录，避免污染项目 data/
    from collector import config

    monkeypatch.setattr(config, "ensure_dir", lambda _name: tmp_path)
    meta = import_dataset(sample_csv, profile_name="demo", out_name="unit_test")
    assert meta["input_rows"] == 3
    assert meta["output_rows"] == 2  # 第三条正文为空，被跳过
    assert (tmp_path / "unit_test.jsonl").exists()


def test_missing_required_column_raises(sample_csv):
    import pandas as pd

    df = pd.read_csv(sample_csv, dtype=str)
    profile = {
        "required": ["text"],
        "columns": {"text": "not_exist_column"},
    }
    with pytest.raises(ImportError_) as exc:
        validate_columns(df, profile)
    assert "not_exist_column" in str(exc.value)
