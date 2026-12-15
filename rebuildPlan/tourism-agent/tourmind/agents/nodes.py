# -*- coding: utf-8 -*-
"""兼容层：`tourmind.agents.nodes` → `workflow.nodes`（同一包对象）。"""

import sys

from workflow import nodes as _nodes

sys.modules[__name__] = _nodes