#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""报告页面截图（图18-图22）：对运行中的 serve 站点截取五个页面。

用法：先 `python main.py serve` 起站，再跑本脚本。
输出 outputs/figures/fig18_index.png ... fig22_security.png
"""

from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from collector import config  # noqa: E402

ROOT = config.project_root()
OUT = ROOT / "outputs" / "figures"
BASE = "http://127.0.0.1:8000"

PAGES = [
    ("fig18_index", "/", 3.0),
    ("fig19_poi", "/poi", 2.5),
    ("fig20_review", "/review", 2.5),
    ("fig21_dashboard", "/dashboard", 3.0),
]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        ctx = browser.new_context(
            viewport={"width": 1440, "height": 900},
            device_scale_factor=2,
            ignore_https_errors=True,
            locale="zh-CN",
        )
        page = ctx.new_page()
        for name, path, wait in PAGES:
            page.goto(BASE + path, wait_until="networkidle", timeout=30000)
            page.wait_for_timeout(int(wait * 1000))
            out = OUT / f"{name}.png"
            page.screenshot(path=str(out), full_page=True)
            print(f"  {out.name}")
        browser.close()


if __name__ == "__main__":
    main()
