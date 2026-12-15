# -*- coding: utf-8 -*-
"""
每个节点的输出 payload。

为什么要有这个：findings 原来是裸 dict，靠 `f.get("node") == name` 认领，
取错时静默拿到 `{}`，前端就显示一对空括号（踩过一次，排查半小时）。
现在每个节点声明自己的模型，compose 阶段统一校验，字段缺了立刻报 warning。
"""

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from .workflow import IssueItem

_BASE = ConfigDict(extra="allow")      # 允许节点附带实验用的额外字段，不因此报错


class SentimentFinding(BaseModel):
    model_config = _BASE
    node: str = "sentiment"
    analyzed: int = 0
    engine: str = ""
    aspects_per_review: float = 0.0
    negative_aspects: dict[str, int] = Field(default_factory=dict)
    positive_aspects: dict[str, int] = Field(default_factory=dict)
    note: Optional[str] = None


class IssueFinding(BaseModel):
    model_config = _BASE
    node: str = "issue"
    object_name: Optional[str] = None
    group_by: str = "aspect"
    issues: list[IssueItem] = Field(default_factory=list)


class TrendFinding(BaseModel):
    model_config = _BASE
    node: str = "trend"
    object_name: Optional[str] = None
    granularity: str = "month"
    points: list[dict] = Field(default_factory=list)
    recent_3m_avg: float = 0.0
    prior_avg: float = 0.0
    change_pct: float = 0.0
    alert: bool = False


class DecisionFinding(BaseModel):
    model_config = _BASE
    node: str = "decision"
    advisories: list[str] = Field(default_factory=list)
    top_share_pct: Optional[int] = None
    level: Optional[str] = None      # out_of_scope / empty 时标注原因


PAYLOADS = {
    "sentiment": SentimentFinding,
    "issue": IssueFinding,
    "trend": TrendFinding,
    "decision": DecisionFinding,
}


def check_findings(findings: list[dict]) -> list[str]:
    """返回不合规的节点名列表；不抛异常，交给调用方决定报警还是忽略。"""
    bad = []
    for f in findings or []:
        name = (f or {}).get("node")
        model = PAYLOADS.get(name)
        if model is None:
            continue
        try:
            model(**f)
        except Exception:
            bad.append(str(name))
    return bad