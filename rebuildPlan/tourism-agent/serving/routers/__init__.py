# -*- coding: utf-8 -*-
"""路由集合。"""

from serving.routers.chat import router as chat_router
from serving.routers.health import router as health_router
from serving.routers.overview import router as overview_router

__all__ = ["chat_router", "overview_router", "health_router"]