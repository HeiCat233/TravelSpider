# -*- coding: utf-8 -*-
"""
工作流输出契约（任务二给平台侧的接口）。

AnalysisResult 是成员 C 唯一需要认的结构；evidence_reviews 是原文回链，
前端靠它渲染证据卡片，答辩时靠它证明结论不是编的。
"""

from typing import Optional

from pydantic import BaseModel, Field


class EvidenceReview(BaseModel):
    review_id: str
    object_name: str = ""
    comment_date: str = ""
    snippet: str = ""


class AnalysisResult(BaseModel):
    query: str
    intent: str = ""
    answer: str = ""
    evidence_reviews: list[EvidenceReview] = Field(default_factory=list)
    stats: dict = Field(default_factory=dict)
    trace: list[dict] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    def to_display(self) -> dict:
        return {
            "query": self.query,
            "intent": self.intent,
            "answer": self.answer,
            "evidence": [e.model_dump() for e in self.evidence_reviews],
            "stats": self.stats,
            "warnings": self.warnings,
        }


class TrendPoint(BaseModel):
    period: str
    total: int = 0
    negative: int = 0


class TrendResult(BaseModel):
    object_name: Optional[str] = None
    granularity: str = "month"
    points: list[TrendPoint] = Field(default_factory=list)
    recent_3m_avg: float = 0.0
    prior_avg: float = 0.0
    change_pct: float = 0.0
    alert: bool = False


class IssueItem(BaseModel):
    aspect: str
    count: int
    sample_ids: list[str] = Field(default_factory=list)


class IssueResult(BaseModel):
    object_name: Optional[str] = None
    issues: list[IssueItem] = Field(default_factory=list)