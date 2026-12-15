# -*- coding: utf-8 -*-
"""
任务二：LangGraph 多智能体工作流。

分工：
    planner.py   意图识别 + 计划（模型给，规则补位、纠偏）
    routing.py   按 plan + trace 跳转（防回跳死循环、支持消融）
    nodes/       sentiment / issue / trend / decision / review / compose
    graph.py     build_graph(disable=...) 装配
    entry.py     run_tourism_analysis(query) 对外唯一入口
"""

from workflow.entry import GRAPH, run_tourism_analysis
from workflow.graph import build_graph
from workflow.state import AgentState, initial_state

__all__ = ["run_tourism_analysis", "build_graph", "GRAPH",
           "AgentState", "initial_state"]