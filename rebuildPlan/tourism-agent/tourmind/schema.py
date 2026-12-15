# -*- coding: utf-8 -*-
"""
兼容层：旧路径 `tourmind.schema` 仍然可用，实际定义已搬到 `contracts/`。

保留原因：`tourmind/` 下还有实验脚本、`eval/`、`webapp/` 在用旧路径，
一次性全改风险大于收益。新代码请直接 `from contracts import Review`。
"""

from contracts.enums import ASPECT, ASPECTS, SENT, SENT_CN
from contracts.review import AspectItem, Review, ReviewAnalysis
from contracts.workflow import (AnalysisResult, EvidenceReview, IssueItem,
                                IssueResult, TrendPoint, TrendResult)
from data_layer.loaders import reviews_from_rows

__all__ = [
    "ASPECT", "ASPECTS", "SENT", "SENT_CN",
    "Review", "AspectItem", "ReviewAnalysis",
    "AnalysisResult", "EvidenceReview", "TrendPoint", "TrendResult",
    "IssueItem", "IssueResult", "reviews_from_rows",
]