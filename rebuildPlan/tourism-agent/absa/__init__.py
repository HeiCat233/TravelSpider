# -*- coding: utf-8 -*-
"""
任务一：方面级情感分析。

对外只暴露三个东西：
    analyze_reviews(reviews)  批处理，带缓存/并发/失败隔离
    analyze_one(review)       单条
    to_rows(results)          展平成 CSV 行给评估和落盘用

内部结构：prompts（提示词）→ detector（LLM 抽取 + 规则降级）→ rules（词表与分句）→ cache（SQLite）
"""

from absa.service import analyze_one, analyze_reviews, to_rows

__all__ = ["analyze_reviews", "analyze_one", "to_rows"]