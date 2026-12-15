# -*- coding: utf-8 -*-
"""兼容层：`tourmind.absa` 保留，实际实现在顶层 `absa/` 包里。"""

from absa import analyze_one, analyze_reviews, to_rows

__all__ = ["analyze_reviews", "analyze_one", "to_rows"]