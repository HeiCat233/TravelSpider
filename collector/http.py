"""HTTP 客户端：限速、重试、robots 校验、可完全关闭网络。

设计原则：默认不允许联网。只有 scheduler 在 --live 模式下把 allow_network
置为 True，才可能真的发请求。dry-run 时 fetch() 直接抛 NetworkDisabled，
调用方据此生成计划而不产生任何流量。
"""

from __future__ import annotations

import random
import time
import urllib.robotparser
from dataclasses import dataclass, field
from typing import Iterable
from urllib.parse import urlparse

import requests

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
]


class NetworkDisabled(RuntimeError):
    """未开启 --live 时尝试发请求。"""


class RobotsDenied(RuntimeError):
    """robots.txt 明确禁止抓取该路径。"""


@dataclass
class FetchResult:
    url: str
    status_code: int
    text: str
    elapsed: float
    from_cache: bool = False
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.status_code == 200 and not self.error


@dataclass
class _HostState:
    last_request_at: float = 0.0
    robots: urllib.robotparser.RobotFileParser | None = None
    robots_checked: bool = False


@dataclass
class HttpClient:
    """按域名限速的会话封装。

    min_interval = 1 / rate_limit_per_host，默认 2 秒一次。
    """

    allow_network: bool = False
    timeout: float = 15.0
    max_retries: int = 3
    backoff_base: float = 1.5
    backoff_jitter: float = 0.4
    rate_limit_per_host: float = 0.5
    respect_robots: bool = True
    user_agent_rotate: bool = True
    session: requests.Session = field(default_factory=requests.Session)
    _hosts: dict[str, _HostState] = field(default_factory=dict)
    request_count: int = 0
    last_url: str = ""

    def _host(self, url: str) -> str:
        return urlparse(url).netloc.lower()

    def _state(self, url: str) -> _HostState:
        host = self._host(url)
        if host not in self._hosts:
            self._hosts[host] = _HostState()
        return self._hosts[host]

    def _throttle(self, url: str) -> None:
        state = self._state(url)
        if self.rate_limit_per_host <= 0:
            return
        min_interval = 1.0 / self.rate_limit_per_host
        wait = state.last_request_at + min_interval - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        state.last_request_at = time.monotonic()

    def _check_robots(self, url: str) -> None:
        if not self.respect_robots:
            return
        state = self._state(url)
        if state.robots_checked:
            parser = state.robots
            if parser is not None and not parser.can_fetch("*", url):
                raise RobotsDenied(url)
            return

        state.robots_checked = True
        parsed = urlparse(url)
        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        parser = urllib.robotparser.RobotFileParser()
        parser.set_url(robots_url)
        try:
            self._throttle(robots_url)
            resp = self.session.get(
                robots_url,
                timeout=self.timeout,
                headers={"User-Agent": self._ua()},
            )
            if resp.status_code == 200:
                parser.parse(resp.text.splitlines())
            else:
                # 拿不到 robots.txt 时按「允许」处理，但记录在 note 里
                parser.parse([])
        except requests.RequestException:
            parser.parse([])
        state.robots = parser
        if not parser.can_fetch("*", url):
            raise RobotsDenied(url)

    def _ua(self) -> str:
        if not self.user_agent_rotate:
            return USER_AGENTS[0]
        return random.choice(USER_AGENTS)

    def _headers(self) -> dict[str, str]:
        return {
            "User-Agent": self._ua(),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Cache-Control": "no-cache",
        }

    def fetch(self, url: str) -> FetchResult:
        if not self.allow_network:
            raise NetworkDisabled(f"网络未开启，拒绝请求 {url}")

        self._check_robots(url)

        last_error = ""
        for attempt in range(self.max_retries):
            self._throttle(url)
            started = time.monotonic()
            try:
                resp = self.session.get(
                    url, timeout=self.timeout, headers=self._headers(), allow_redirects=True
                )
                elapsed = time.monotonic() - started
                self.request_count += 1
                self.last_url = url
                if resp.encoding in (None, "ISO-8859-1"):
                    resp.encoding = resp.apparent_encoding or "utf-8"
                if resp.status_code == 200:
                    return FetchResult(url, resp.status_code, resp.text, elapsed)
                if resp.status_code in (403, 429, 503):
                    # 反爬信号，重试也没用，直接上报 blocked
                    return FetchResult(
                        url, resp.status_code, "", elapsed, error=f"HTTP {resp.status_code}"
                    )
                last_error = f"HTTP {resp.status_code}"
            except requests.RequestException as exc:
                elapsed = time.monotonic() - started
                last_error = type(exc).__name__
            if attempt < self.max_retries - 1:
                backoff = self.backoff_base ** (attempt + 1)
                backoff += random.uniform(0, self.backoff_jitter)
                time.sleep(backoff)
        return FetchResult(url, 0, "", 0.0, error=last_error or "unknown")

    def close(self) -> None:
        self.session.close()


def build_client(settings: dict, allow_network: bool) -> HttpClient:
    crawl = settings.get("crawl") or {}
    return HttpClient(
        allow_network=allow_network,
        timeout=float(crawl.get("request_timeout", 15)),
        max_retries=int(crawl.get("max_retries", 3)),
        backoff_base=float(crawl.get("backoff_base", 1.5)),
        backoff_jitter=float(crawl.get("backoff_jitter", 0.4)),
        rate_limit_per_host=float(crawl.get("rate_limit_per_host", 0.5)),
        respect_robots=bool(crawl.get("respect_robots", True)),
        user_agent_rotate=bool(crawl.get("user_agent_rotate", True)),
    )
