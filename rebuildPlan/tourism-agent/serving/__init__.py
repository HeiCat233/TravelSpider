# -*- coding: utf-8 -*-
"""服务层：Web 入口、SSE 编码、两条链路的桥接。"""

from serving.app import app, create_app

__all__ = ["app", "create_app"]