"""外部数据集导入器。

把任意评论表按 config/dataset_map.yaml 的列映射，转成内部 Review schema，
写 data/raw/<source>.jsonl。支持 csv / jsonl / parquet。

设计原则：
- 缺必填列直接报错并列出缺了哪几列，不做静默跳过。
- 不猜列名，一切以 yaml 为准。
- 导入产物带 meta.json，记录原始文件、行数、映射 profile，便于回溯。
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

import pandas as pd

from collector import config
from collector.models import Review, dump_jsonl
from collector.parsers.common import normalize_date, to_float


class ImportError_(Exception):
    """导入失败，携带可读的失败原因。"""


def load_table(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix in (".csv", ".tsv"):
        sep = "\t" if suffix == ".tsv" else ","
        return pd.read_csv(path, sep=sep, dtype=str, keep_default_na=False, encoding="utf-8")
    if suffix == ".jsonl":
        return pd.read_json(path, lines=True, dtype=str)
    if suffix == ".json":
        return pd.read_json(path, dtype=str)
    if suffix in (".parquet", ".pq"):
        return pd.read_parquet(path)
    raise ImportError_(f"不支持的文件类型: {suffix}（支持 csv / jsonl / json / parquet）")


def get_profile(name: str) -> dict[str, Any]:
    profiles = config.dataset_map().get("profiles") or {}
    if name not in profiles:
        available = ", ".join(profiles.keys()) or "（无）"
        raise ImportError_(f"dataset_map.yaml 里没有 profile {name!r}，可用: {available}")
    return profiles[name]


def validate_columns(df: pd.DataFrame, profile: dict[str, Any]) -> None:
    mapping: dict[str, Any] = profile.get("columns") or {}
    missing_required = []
    for field in profile.get("required") or []:
        col = mapping.get(field)
        if not col:
            missing_required.append(f"{field}(未配置映射)")
        elif col not in df.columns:
            missing_required.append(f"{field}->{col}")
    if missing_required:
        raise ImportError_(
            "缺少必填列: " + ", ".join(missing_required)
            + "\n实际列名: " + ", ".join(map(str, df.columns[:40]))
        )


def extract_poi_from_text(text: str) -> str:
    """从正文中匹配 poi_alias 里的标准景点名。

    用于只有笔记正文、没有 POI 列的数据集：取正文中最早出现的景点，
    同位置取更长的别名，避免「大理」抢先命中「大理古城」以外的场景。
    """
    aliases = (config.poi_alias().get("aliases") or {})
    best, best_pos, best_len = "", 10 ** 9, 0
    for canon, variants in aliases.items():
        for variant in (variants or [canon]):
            pos = text.find(variant)
            if pos < 0:
                continue
            if pos < best_pos or (pos == best_pos and len(variant) > best_len):
                best, best_pos, best_len = canon, pos, len(variant)
            break
    return best


def iter_reviews(
    df: pd.DataFrame,
    profile: dict[str, Any],
    source_name: str,
) -> Iterator[Review]:
    mapping: dict[str, Any] = profile.get("columns") or {}
    defaults: dict[str, Any] = profile.get("defaults") or {}
    scale = float(profile.get("rating_scale") or 5)
    date_format = profile.get("date_format") or ""
    default_city = profile.get("default_city") or "昆明"
    stamp = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

    def pick(row: pd.Series, field: str) -> str:
        col = mapping.get(field)
        if col and col in df.columns:
            value = row.get(col)
            if value is not None and str(value).strip() != "":
                return str(value).strip()
        default = defaults.get(field)
        return "" if default is None else str(default)

    for index, row in df.iterrows():
        text = pick(row, "text")
        if not text:
            continue

        raw_rating = pick(row, "rating")
        rating = to_float(raw_rating)
        if rating is not None and scale and scale != 5:
            rating = round(rating * 5.0 / scale, 2)

        raw_date = pick(row, "date")
        if raw_date and date_format:
            try:
                date = datetime.strptime(raw_date, date_format).strftime("%Y-%m-%d")
            except ValueError:
                date = normalize_date(raw_date)
        else:
            date = normalize_date(raw_date)

        poi_name = pick(row, "poi_name")
        if profile.get("poi_extract") == "text_alias":
            poi_name = extract_poi_from_text(text) or poi_name or "综合文旅"
        poi_id = pick(row, "poi_id") or f"{source_name}-{index}"
        review_id = pick(row, "review_id") or f"{source_name}-{index}"

        yield Review(
            review_id=str(review_id),
            poi_id=str(poi_id),
            poi_name=poi_name,
            city=pick(row, "city") or default_city,
            district=pick(row, "district"),
            category=pick(row, "category"),
            rating=rating,
            text=text,
            date=date,
            source=source_name,
            crawl_ts=stamp,
            url=pick(row, "url"),
        )


def import_dataset(
    path: Path,
    profile_name: str,
    out_name: str | None = None,
    limit: int | None = None,
) -> dict[str, Any]:
    if not path.exists():
        raise ImportError_(f"文件不存在: {path}")
    profile = get_profile(profile_name)
    df = load_table(path)
    validate_columns(df, profile)
    if limit:
        df = df.head(limit)

    source_name = out_name or profile.get("source") or "external"
    rows = list(iter_reviews(df, profile, source_name))
    if not rows:
        raise ImportError_("映射后没有任何有效行（text 列全为空？）")

    raw_dir = config.ensure_dir("data/raw")
    out_path = raw_dir / f"{source_name}.jsonl"
    written = dump_jsonl(rows, str(out_path))

    meta = {
        "source": source_name,
        "origin_file": str(path),
        "profile": profile_name,
        "input_rows": int(len(df)),
        "output_rows": written,
        "imported_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "columns": list(map(str, df.columns)),
    }
    with open(raw_dir / f"{source_name}.meta.json", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)
    return meta
