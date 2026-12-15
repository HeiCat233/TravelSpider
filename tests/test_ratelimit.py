"""限流测试：令牌桶的补充、耗尽与恢复。"""

from __future__ import annotations

import pytest

from security.ratelimit import RateLimiter


def test_bucket_allows_burst_up_to_capacity():
    limiter = RateLimiter(rate=1.0, capacity=3.0)
    assert all(limiter.allow("u", now=0.0) for _ in range(3))
    assert limiter.allow("u", now=0.0) is False


def test_bucket_refills_over_time():
    limiter = RateLimiter(rate=1.0, capacity=2.0)
    limiter.allow("u", now=0.0)
    limiter.allow("u", now=0.0)
    assert limiter.allow("u", now=0.0) is False
    assert limiter.allow("u", now=1.0) is True


def test_bucket_is_per_key():
    limiter = RateLimiter(rate=0.0, capacity=1.0)
    assert limiter.allow("a", now=0.0) is True
    assert limiter.allow("a", now=0.0) is False
    assert limiter.allow("b", now=0.0) is True


def test_retry_after_reports_wait():
    limiter = RateLimiter(rate=2.0, capacity=1.0)
    limiter.allow("u", now=0.0)
    # 桶已空，补一个令牌需要 1/2.0 = 0.5 秒
    assert limiter.retry_after("u", now=0.0) == pytest.approx(0.5)
    # 1 秒后桶已补满，等待时间归零
    assert limiter.retry_after("u", now=1.0) == pytest.approx(0.0)


def test_reset_clears_state():
    limiter = RateLimiter(rate=0.0, capacity=1.0)
    limiter.allow("u", now=0.0)
    limiter.reset()
    assert limiter.allow("u", now=0.0) is True
