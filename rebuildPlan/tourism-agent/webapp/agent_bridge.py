# -*- coding: utf-8 -*-
"""兼容层：`webapp.agent_bridge` → `serving.bridge`（同一模块对象）。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from serving import bridge as _bridge  # noqa: E402

sys.modules[__name__] = _bridge