"""审计日志：谁在什么时候对哪个资源做了什么，结果如何。

写入独立 SQLite 表，只追加不更新。密码、token、密文一律不落日志。
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path

from collector import config

AUDIT_DB_ENV = "KUNMING_AUDIT_DB"

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    actor TEXT NOT NULL,
    role TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT NOT NULL,
    result TEXT NOT NULL,
    ip TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log(ts);
"""


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    """连接审计库。

    优先级：显式参数 > 环境变量 KUNMING_AUDIT_DB > settings.yaml 的 db_path。
    环境变量这一层是为了让测试与演示用独立库，不污染主库。
    """
    env_path = os.environ.get(AUDIT_DB_ENV)
    if db_path is not None:
        path = db_path
    elif env_path:
        path = Path(env_path)
    else:
        path = config.get_path("db_path")
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    return conn


def record(
    actor: str,
    role: str,
    action: str,
    target: str,
    result: str,
    ip: str = "",
    detail: str = "",
    db_path: Path | None = None,
) -> None:
    conn = connect(db_path)
    try:
        conn.execute(
            "INSERT INTO audit_log (ts, actor, role, action, target, result, ip, detail)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
                actor,
                role,
                action,
                target,
                result,
                ip,
                detail[:500],
            ),
        )
        conn.commit()
    finally:
        conn.close()


def recent(limit: int = 50, db_path: Path | None = None) -> list[dict]:
    conn = connect(db_path)
    try:
        rows = conn.execute(
            "SELECT ts, actor, role, action, target, result, ip FROM audit_log"
            " ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    finally:
        conn.close()
    return [
        {
            "ts": row[0],
            "actor": row[1],
            "role": row[2],
            "action": row[3],
            "target": row[4],
            "result": row[5],
            "ip": row[6],
        }
        for row in rows
    ]
