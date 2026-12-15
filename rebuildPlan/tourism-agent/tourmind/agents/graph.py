# -*- coding: utf-8 -*-
"""兼容层：`tourmind.agents.graph` → `workflow.graph`（同一模块对象）。"""

import sys

from workflow import graph as _graph

sys.modules[__name__] = _graph