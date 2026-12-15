# -*- coding: utf-8 -*-
"""兼容层：`webapp.agent_core` → `serving.baseline`（同一模块对象）。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from serving import baseline as _baseline  # noqa: E402

sys.modules[__name__] = _baseline