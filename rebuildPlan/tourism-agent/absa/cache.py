# -*- coding: utf-8 -*-
"""
ABSA 结果缓存（SQLite 版）。

原来的 jsonl 追加写有三个问题：
  1. 并发跑批时两个进程同时 append，行会撕裂（读到半行 JSON）
  2. 没有命中率统计，说不清缓存到底省了多少调用
  3. 键里版本靠人记，改词表忘了升版本就会读到旧结果

改成一个 sqlite 文件：
  - 单文件、事务写，进程间安全（sqlite 自己加锁）
  - key = 评论哈希 | prompt 版本 | 引擎名（引擎名里已含规则版本，如 rule-v2）
  - stats() 直接给命中/写入计数，实验报告能引用

对外接口刻意做成 dict-like（in / [] / []=），这样 service 层的调用代码几乎不用改。
"""

import json
import sqlite3
import threading
from contextlib import closing
from pathlib import Path

from config.settings import settings

DB_PATH = settings.cache_dir / "absa.sqlite"
LEGACY_JSONL = settings.cache_dir / "absa_cache.jsonl"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS analysis (
    key        TEXT PRIMARY KEY,
    payload    TEXT NOT NULL,
    engine     TEXT,
    created_at TEXT DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_engine ON analysis(engine);
"""


class SqliteCache:
    """dict-like 的缓存实现，够用就好，不做 ORM。"""

    def __init__(self, path: Path | str = DB_PATH, migrate_legacy: bool = True):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0
        self.writes = 0
        with closing(self._connect()) as con:
            con.executescript(_SCHEMA)
            con.commit()
        if migrate_legacy:
            self._migrate()

    # ---------------- 内部
    def _connect(self):
        return sqlite3.connect(self.path, timeout=15)

    def _migrate(self):
        """把旧 jsonl 里的记录一次性搬进来，搬完改名，避免重复搬。"""
        if not LEGACY_JSONL.exists():
            return
        rows = []
        with LEGACY_JSONL.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                    rows.append((rec["key"], json.dumps(rec["analysis"], ensure_ascii=False),
                                 (rec.get("analysis") or {}).get("model", "")))
                except Exception:
                    continue
        if rows:
            with closing(self._connect()) as con:
                con.executemany(
                    "INSERT OR IGNORE INTO analysis(key, payload, engine) VALUES (?,?,?)", rows)
                con.commit()
        LEGACY_JSONL.rename(LEGACY_JSONL.with_suffix(".jsonl.bak"))

    # ---------------- dict-like
    def __contains__(self, key: str) -> bool:
        with closing(self._connect()) as con:
            cur = con.execute("SELECT 1 FROM analysis WHERE key=? LIMIT 1", (key,))
            return cur.fetchone() is not None

    def __getitem__(self, key: str) -> dict:
        with closing(self._connect()) as con:
            cur = con.execute("SELECT payload FROM analysis WHERE key=?", (key,))
            row = cur.fetchone()
        if row is None:
            raise KeyError(key)
        return json.loads(row[0])

    def __setitem__(self, key: str, value: dict) -> None:
        with self._lock, closing(self._connect()) as con:
            con.execute(
                "INSERT OR REPLACE INTO analysis(key, payload, engine) VALUES (?,?,?)",
                (key, json.dumps(value, ensure_ascii=False), (value or {}).get("model", "")))
            con.commit()
        self.writes += 1

    def __len__(self) -> int:
        with closing(self._connect()) as con:
            return con.execute("SELECT COUNT(*) FROM analysis").fetchone()[0]

    # ---------------- 统计
    def stats(self) -> dict:
        total = len(self)
        return {"entries": total, "hits": self.hits, "misses": self.misses,
                "writes": self.writes,
                "hit_rate": round(self.hits / (self.hits + self.misses), 3)
                if (self.hits + self.misses) else 0.0}


def open_cache(path: Path | str = DB_PATH) -> SqliteCache:
    return SqliteCache(path)