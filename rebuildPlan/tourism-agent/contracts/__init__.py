# -*- coding: utf-8 -*-
"""契约包：只放数据模型与版本常量，不写业务逻辑，不 import 任何上层包。"""

from .enums import (ASPECT, ASPECTS, EVENT_PROTOCOL, PROBE_VERSION,
                    PROMPT_VERSION, RULE_VERSION, SENT, SENT_CN)
from .events import PROTOCOL, validate_event
from .node_payloads import (DecisionFinding, IssueFinding, SentimentFinding,
                            TrendFinding, check_findings)
from .review import AspectItem, Review, ReviewAnalysis
from .workflow import (AnalysisResult, EvidenceReview, IssueItem, IssueResult,
                       TrendPoint, TrendResult)

__all__ = [
    "ASPECT", "ASPECTS", "SENT", "SENT_CN",
    "PROMPT_VERSION", "RULE_VERSION", "PROBE_VERSION", "EVENT_PROTOCOL",
    "Review", "AspectItem", "ReviewAnalysis",
    "AnalysisResult", "EvidenceReview", "TrendPoint", "TrendResult",
    "IssueItem", "IssueResult",
    "SentimentFinding", "IssueFinding", "TrendFinding", "DecisionFinding",
    "check_findings",
    "PROTOCOL", "validate_event",
]