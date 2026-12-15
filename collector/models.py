"""采集层的内部数据契约。

所有来源（真实抓取、外部数据集导入）都必须先落到这两个结构，
下游的清洗、分析、可视化只认这里定义的字段名。
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Iterable

# 来源状态：只有 ok 才允许产出数据行
STATUS_OK = "ok"
STATUS_BLOCKED = "blocked"
STATUS_PARSE_FAILED = "parse_failed"
STATUS_NETWORK_ERROR = "network_error"
STATUS_ROBOTS_DENIED = "robots_denied"
STATUS_SKIPPED = "skipped"

VALID_STATUS = {
    STATUS_OK,
    STATUS_BLOCKED,
    STATUS_PARSE_FAILED,
    STATUS_NETWORK_ERROR,
    STATUS_ROBOTS_DENIED,
    STATUS_SKIPPED,
}


@dataclass
class Review:
    """一条评论。字段顺序即 CSV / JSONL 列顺序。

    poi_key 是清洗阶段归一后的标准名（跨源合并同名 POI 的聚合键）；
    采集侧留空，由 processing.clean 回填。必须是正式字段而不是动态属性：
    build 阶段从 JSONL 读回时，动态属性会丢失，POI 聚合就会退化成
    按原始变体名分组。
    """

    review_id: str
    poi_id: str
    poi_name: str
    city: str
    district: str
    category: str
    rating: float | None
    text: str
    date: str
    source: str
    crawl_ts: str
    url: str
    poi_key: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, row: dict[str, Any]) -> "Review":
        return cls(
            review_id=str(row.get("review_id") or ""),
            poi_id=str(row.get("poi_id") or ""),
            poi_name=str(row.get("poi_name") or ""),
            city=str(row.get("city") or ""),
            district=str(row.get("district") or ""),
            category=str(row.get("category") or ""),
            rating=_to_float(row.get("rating")),
            text=str(row.get("text") or ""),
            date=str(row.get("date") or ""),
            source=str(row.get("source") or ""),
            crawl_ts=str(row.get("crawl_ts") or ""),
            url=str(row.get("url") or ""),
            poi_key=str(row.get("poi_key") or ""),
        )


@dataclass
class POI:
    """一个景点 / 酒店 / 餐饮场所。"""

    poi_id: str
    name: str
    city: str
    district: str
    category: str
    lat: float | None
    lng: float | None
    avg_rating: float | None
    review_count: int | None
    url: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, row: dict[str, Any]) -> "POI":
        return cls(
            poi_id=str(row.get("poi_id") or ""),
            name=str(row.get("name") or ""),
            city=str(row.get("city") or ""),
            district=str(row.get("district") or ""),
            category=str(row.get("category") or ""),
            lat=_to_float(row.get("lat")),
            lng=_to_float(row.get("lng")),
            avg_rating=_to_float(row.get("avg_rating")),
            review_count=_to_int(row.get("review_count")),
            url=str(row.get("url") or ""),
        )


@dataclass
class SourceResult:
    """一个采集源一次运行的结果。

    关键约束：status 不是 ok 时，rows 必须是空列表。
    这条约束由 tests/test_collector.py 断言，防止再出现「拿硬编码列表冒充爬取结果」。
    """

    source: str
    status: str
    rows: list[Review] = field(default_factory=list)
    http_code: int | None = None
    elapsed: float = 0.0
    note: str = ""
    urls_tried: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.status not in VALID_STATUS:
            raise ValueError(f"非法状态: {self.status}")
        if self.status != STATUS_OK and self.rows:
            raise ValueError(
                f"来源 {self.source} 状态为 {self.status} 却带了 {len(self.rows)} 行数据；"
                "失败来源必须返回空列表"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "status": self.status,
            "rows": len(self.rows),
            "http_code": self.http_code,
            "elapsed": round(self.elapsed, 3),
            "note": self.note,
            "urls_tried": self.urls_tried,
        }


def dump_jsonl(rows: Iterable[Review], path: str) -> int:
    """把评论写成 JSONL，返回写入条数。"""
    count = 0
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row.to_dict(), ensure_ascii=False) + "\n")
            count += 1
    return count


def load_jsonl(path: str) -> list[Review]:
    rows: list[Review] = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rows.append(Review.from_dict(json.loads(line)))
    return rows


def _to_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None
