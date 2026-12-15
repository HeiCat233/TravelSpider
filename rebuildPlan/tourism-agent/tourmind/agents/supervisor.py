# -*- coding: utf-8 -*-
"""兼容层：`tourmind.agents.supervisor` → `workflow.planner`（同一模块对象）。"""

import sys

from workflow import planner as _planner

sys.modules[__name__] = _planner