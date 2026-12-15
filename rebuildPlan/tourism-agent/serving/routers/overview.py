# -*- coding: utf-8 -*-
"""概览路由：GET /api/overview（数据集规模、对象数、负面占比），前端首屏用。"""

from fastapi import APIRouter

router = APIRouter()


@router.get("/api/overview")
def api_overview():
    from serving.baseline import overview
    return overview()