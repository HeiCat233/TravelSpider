"""采集调度器：手写优先队列 + visited 集合 + 断点续爬。

两种模式：
- dry-run（默认）：不发任何网络请求，只把「将要访问的 URL 计划」返回给上层打印。
- live：真正发请求，解析后写 JSONL checkpoint，中断可续。

优先级数值越小越先访问：列表页 0 < 详情页 1 < 评论分页 2。
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse

from collector import config
from collector.http import HttpClient, NetworkDisabled, RobotsDenied
from collector.models import (
    STATUS_BLOCKED,
    STATUS_NETWORK_ERROR,
    STATUS_OK,
    STATUS_PARSE_FAILED,
    STATUS_ROBOTS_DENIED,
    STATUS_SKIPPED,
    Review,
    SourceResult,
    dump_jsonl,
)
from collector.parsers import PARSERS


@dataclass(order=True)
class Task:
    priority: int
    url: str = field(compare=False)
    source: str = field(compare=False)
    depth: int = field(compare=False, default=0)


class PriorityQueue:
    """手写二叉小顶堆。不依赖 heapq，方便在报告里讲清楚调度逻辑。"""

    def __init__(self) -> None:
        self._heap: list[Task] = []

    def __len__(self) -> int:
        return len(self._heap)

    def push(self, task: Task) -> None:
        self._heap.append(task)
        self._sift_up(len(self._heap) - 1)

    def pop(self) -> Task:
        if not self._heap:
            raise IndexError("队列为空")
        last = self._heap.pop()
        if not self._heap:
            return last
        top = self._heap[0]
        self._heap[0] = last
        self._sift_down(0)
        return top

    def _sift_up(self, index: int) -> None:
        while index > 0:
            parent = (index - 1) // 2
            if self._heap[parent] <= self._heap[index]:
                break
            self._heap[parent], self._heap[index] = self._heap[index], self._heap[parent]
            index = parent

    def _sift_down(self, index: int) -> None:
        size = len(self._heap)
        while True:
            left = 2 * index + 1
            right = left + 1
            smallest = index
            if left < size and self._heap[left] < self._heap[smallest]:
                smallest = left
            if right < size and self._heap[right] < self._heap[smallest]:
                smallest = right
            if smallest == index:
                return
            self._heap[index], self._heap[smallest] = self._heap[smallest], self._heap[index]
            index = smallest


@dataclass
class CrawlPlan:
    source: str
    entry_url: str
    estimated_pages: int
    interval_seconds: float
    note: str

    def describe(self) -> str:
        return (
            f"[{self.source}] {self.entry_url}  "
            f"预计 {self.estimated_pages} 页，间隔 {self.interval_seconds:.1f}s  —— {self.note}"
        )


class Scheduler:
    def __init__(
        self,
        client: HttpClient,
        settings: dict,
        limit: int | None = None,
        checkpoint_path: Path | None = None,
    ) -> None:
        self.client = client
        self.settings = settings
        self.limit = limit or int((settings.get("crawl") or {}).get("default_limit", 20))
        self.max_pages = int((settings.get("crawl") or {}).get("max_pages_per_source", 20))
        self.checkpoint_every = int((settings.get("crawl") or {}).get("checkpoint_every", 50))
        self.checkpoint_path = checkpoint_path
        self.queue = PriorityQueue()
        self.visited: set[str] = set()
        self.results: list[SourceResult] = []
        self._buffer: list[Review] = []
        self._written = 0

    # ---------- dry-run ----------

    def plan(self, source: dict) -> CrawlPlan:
        entry = urljoin(source["base"], source["entry"])
        rate = float((self.settings.get("crawl") or {}).get("rate_limit_per_host", 0.5))
        interval = 1.0 / rate if rate > 0 else 0.0
        return CrawlPlan(
            source=source["id"],
            entry_url=entry,
            estimated_pages=min(self.max_pages, 20),
            interval_seconds=interval,
            note=source.get("note", ""),
        )

    # ---------- live ----------

    def run_source(self, source: dict) -> SourceResult:
        started = time.monotonic()
        entry = urljoin(source["base"], source["entry"])
        self.queue.push(Task(priority=0, url=entry, source=source["id"]))
        parser = PARSERS.get(source["id"])
        urls_tried: list[str] = []
        collected: list[Review] = []
        last_code: int | None = None
        blocked = False
        parse_failed = False
        robots_denied = False
        network_error = False
        note = ""
        pages = 0

        while len(self.queue) and pages < self.max_pages and len(collected) < self.limit:
            task = self.queue.pop()
            if task.url in self.visited:
                continue
            self.visited.add(task.url)
            urls_tried.append(task.url)
            pages += 1

            try:
                fetched = self.client.fetch(task.url)
            except NetworkDisabled as exc:
                note = str(exc)
                network_error = True
                break
            except RobotsDenied:
                robots_denied = True
                note = f"robots.txt 禁止: {task.url}"
                continue

            last_code = fetched.status_code
            if not fetched.ok:
                if fetched.status_code in (403, 429, 503):
                    blocked = True
                    note = f"反爬拦截 HTTP {fetched.status_code}"
                else:
                    network_error = True
                    note = fetched.error or f"HTTP {fetched.status_code}"
                continue

            if parser is None:
                parse_failed = True
                note = f"没有为 {source['id']} 注册解析器"
                break

            rows = parser(fetched.text, task.url)
            if not rows:
                parse_failed = True
                note = note or "页面解析不到记录（可能是 JS 壳页或结构变更）"
                continue

            collected.extend(rows)
            self._buffer.extend(rows)
            self._maybe_checkpoint()

            # 只在第一页（列表页）发现后续详情页，控制深度
            if task.depth == 0:
                for row in rows[: self.max_pages]:
                    if row.url and row.url.startswith("http"):
                        self.queue.push(
                            Task(priority=1, url=row.url, source=source["id"], depth=1)
                        )

        self._flush_checkpoint()
        elapsed = time.monotonic() - started

        if collected:
            status = STATUS_OK
        elif blocked:
            status = STATUS_BLOCKED
        elif robots_denied:
            status = STATUS_ROBOTS_DENIED
        elif parse_failed:
            status = STATUS_PARSE_FAILED
        elif network_error:
            status = STATUS_NETWORK_ERROR
        else:
            status = STATUS_SKIPPED

        result = SourceResult(
            source=source["id"],
            status=status,
            rows=collected[: self.limit],
            http_code=last_code,
            elapsed=elapsed,
            note=note,
            urls_tried=urls_tried,
        )
        self.results.append(result)
        return result

    def _maybe_checkpoint(self) -> None:
        if self.checkpoint_path is None:
            return
        if len(self._buffer) - self._written >= self.checkpoint_every:
            self._flush_checkpoint()

    def _flush_checkpoint(self) -> None:
        if self.checkpoint_path is None or not self._buffer:
            return
        self.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.checkpoint_path, "a", encoding="utf-8") as fh:
            for row in self._buffer[self._written :]:
                fh.write(json.dumps(row.to_dict(), ensure_ascii=False) + "\n")
        self._written = len(self._buffer)

    def save_output(self, rows: list[Review], path: Path) -> int:
        path.parent.mkdir(parents=True, exist_ok=True)
        return dump_jsonl(rows, str(path))


def load_manifest(path: Path) -> dict:
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def save_manifest(path: Path, results: list[SourceResult], mode: str, extra: dict | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "mode": mode,
        "generated_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "sources": [r.to_dict() for r in results],
        "total_rows": sum(len(r.rows) for r in results),
        "ok_sources": sum(1 for r in results if r.status == STATUS_OK),
    }
    if extra:
        payload.update(extra)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)


def build_checkpoint_path(source_id: str) -> Path:
    return config.ensure_dir("data/checkpoints") / f"{source_id}.jsonl"


def url_host(url: str) -> str:
    return urlparse(url).netloc.lower()
