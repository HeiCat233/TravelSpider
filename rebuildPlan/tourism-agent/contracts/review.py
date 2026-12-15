# -*- coding: utf-8 -*-
"""
评论与分析结果契约（任务一的输入输出）。

三条硬约束：
  1. 方面只能取 ASPECT 里的值，模型自造写法直接被 pydantic 拒掉
  2. evidence 必须来自原文，不做改写（评估环节靠 substring 命中判定）
  3. 单条失败填 error，不抛异常——一条坏数据不能毁掉整批
"""

from typing import Optional

from pydantic import BaseModel, Field

from .enums import ASPECT, SENT


class Review(BaseModel):
    """一条评论。缺 text 或 review_id 直接拒收。"""
    review_id: str
    object_name: str = ""
    category: str = "酒店"          # 景点 / 酒店 / 餐饮
    region: str = ""
    comment_date: str = ""          # YYYY-MM-DD
    rating: Optional[int] = None
    text: str


class AspectItem(BaseModel):
    aspect: ASPECT
    opinion: str = Field(description="对该方面的具体看法，20 字以内")
    sentiment: SENT
    evidence: str = Field(description="原文片段，必须能在评论正文中原文命中")


class ReviewAnalysis(BaseModel):
    review_id: str
    overall: SENT = "neutral"       # 整条评论的总体情感，与方面级分开
    aspects: list[AspectItem] = Field(default_factory=list)
    model: str = ""                 # 实验必须记录
    prompt_version: str = ""        # 实验必须记录
    error: Optional[str] = None     # 失败时填原因，不抛异常

    def evidence_hits(self, text: str) -> tuple[int, int]:
        """返回 (命中数, 总数)。用于证据引用正确率。"""
        if not self.aspects:
            return 0, 0
        hit = sum(1 for a in self.aspects if a.evidence and a.evidence in text)
        return hit, len(self.aspects)