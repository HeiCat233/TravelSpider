# -*- coding: utf-8 -*-
"""兼容层：`tourmind.agents.review` → `workflow.nodes.review`（同一模块对象）。"""

import sys

from workflow.nodes import review as _review

sys.modules[__name__] = _review