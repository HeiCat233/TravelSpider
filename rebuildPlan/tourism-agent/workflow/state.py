# -*- coding: utf-8 -*-
"""
LangGraph 共享状态。

三条设计约束（改之前想清楚）：
  1. 只放 id 和统计结果，不放评论原文 —— 原文一进 state，token 成本和序列化都会失控
  2. findings / warnings / trace 用 operator.add 累加，节点只返回自己那部分
  3. 节点失败不抛异常，写进 warnings 后继续，保证任务完成率
"""

import operator
from typing import Annotated, TypedDict


class AgentState(TypedDict, total=False):
    query: str                                    # 用户原始问题
    intent: str                                   # single_object / trend_alert / overview / direct
    filters: dict                                 # 传给数据层的筛选条件
    plan: list[str]                               # 需要执行的节点顺序
    search_queries: list[str]                     # 联网检索词（由 supervisor 生成）
    findings: Annotated[list[dict], operator.add]  # 各节点的阶段性结论
    stats: dict                                   # 汇总统计，给前端画图
    answer: str                                   # 最终自然语言结论
    structured: dict                              # 多维度结构化回答（前端卡片渲染）
    evidence_reviews: list[dict]                  # 证据评论（id + 片段）
    warnings: Annotated[list[str], operator.add]  # 审核与异常记录
    trace: Annotated[list[dict], operator.add]    # 每个节点的执行记录


def initial_state(query: str) -> AgentState:
    return AgentState(
        query=query, intent="", filters={}, plan=[],
        search_queries=[],
        findings=[], stats={}, answer="", evidence_reviews=[],
        structured={},
        warnings=[], trace=[],
    )
