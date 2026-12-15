"""按主体的令牌桶限流。

设计取舍：
- 用令牌桶而非固定窗口。固定窗口在窗口边界会出现双倍突发，
  令牌桶按恒定速率补充，突发上限由桶容量控制，更平滑。
- 状态放进程内存。课程演示是单进程，够用；多进程部署需换成 Redis，
  这一点在报告里写明，不假装它是分布式方案。
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field


@dataclass
class _Bucket:
    tokens: float
    updated_at: float


@dataclass
class RateLimiter:
    rate: float = 1.0          # 每秒补充的令牌数
    capacity: float = 10.0     # 桶容量，即允许的突发次数
    _buckets: dict[str, _Bucket] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def allow(self, key: str, cost: float = 1.0, now: float | None = None) -> bool:
        current = now if now is not None else time.monotonic()
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = _Bucket(tokens=self.capacity, updated_at=current)
                self._buckets[key] = bucket

            elapsed = max(current - bucket.updated_at, 0.0)
            bucket.tokens = min(self.capacity, bucket.tokens + elapsed * self.rate)
            bucket.updated_at = current

            if bucket.tokens < cost:
                return False
            bucket.tokens -= cost
            return True

    def retry_after(self, key: str, cost: float = 1.0, now: float | None = None) -> float:
        """还需等待多少秒才能拿到足够令牌。"""
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                return 0.0
            current = now if now is not None else time.monotonic()
            elapsed = max(current - bucket.updated_at, 0.0)
            tokens = min(self.capacity, bucket.tokens + elapsed * self.rate)
            missing = cost - tokens
            return max(missing, 0.0) / self.rate if self.rate > 0 else 0.0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
