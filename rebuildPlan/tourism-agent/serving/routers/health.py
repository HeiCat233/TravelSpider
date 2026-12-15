# -*- coding: utf-8 -*-
"""健康检查：GET /api/health（含模型是否接通、当前链路模式、协议版本）。"""

import os

from fastapi import APIRouter

from contracts.enums import EVENT_PROTOCOL
from core import llm

router = APIRouter()


@router.get("/api/health")
def api_health():
    return {
        "ok": True,
        "mode": os.getenv("WEB_MODE", "graph"),
        "model": llm.model_name(),
        "live": llm.is_live(),
        "event_protocol": EVENT_PROTOCOL,
    }