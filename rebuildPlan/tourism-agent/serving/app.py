# -*- coding: utf-8 -*-
"""
FastAPI 应用工厂。

启动方式（三种等价，选一个）：
    python -m cli.main serve
    python webapp/server.py            # 兼容旧入口，内部就是调这里
    uvicorn serving.app:app --port 8000

静态资源：`/assets/*` 走 web/assets，`/` 返回 web/index.html。
"""

import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from serving.routers import chat_router, health_router, overview_router  # noqa: E402

WEB_DIR = ROOT / "web"
INDEX = WEB_DIR / "index.html"


def create_app() -> FastAPI:
    app = FastAPI(title="昆明文旅评论智能分析 · 多智能体工作台")
    app.include_router(overview_router)
    app.include_router(chat_router)
    app.include_router(health_router)

    assets = WEB_DIR / "assets"
    if assets.exists():
        app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")

    @app.get("/")
    def index():
        return FileResponse(INDEX, media_type="text/html; charset=utf-8")

    return app


app = create_app()