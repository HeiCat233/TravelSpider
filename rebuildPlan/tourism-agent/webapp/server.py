# -*- coding: utf-8 -*-
"""
旧启动入口（保留，方便直接 `python webapp/server.py`）。

真正的应用在 `serving/app.py`；这里只负责把项目根挂进 sys.path 并起 uvicorn。
"""

import os
import sys

import uvicorn

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from serving.app import app  # noqa: E402


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")