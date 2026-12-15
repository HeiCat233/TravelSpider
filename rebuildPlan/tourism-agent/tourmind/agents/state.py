# -*- coding: utf-8 -*-
"""兼容层：`tourmind.agents.state` → `workflow.state`（同一模块对象）。"""

import sys

from workflow import state as _state

sys.modules[__name__] = _state