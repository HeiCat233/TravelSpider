# -*- coding: utf-8 -*-
"""兼容层：`tourmind.agents` → `workflow`。新代码请直接 `from workflow import run_tourism_analysis`。"""

from workflow import (AgentState, build_graph, initial_state,
                      run_tourism_analysis)

__all__ = ["run_tourism_analysis", "build_graph", "AgentState", "initial_state"]