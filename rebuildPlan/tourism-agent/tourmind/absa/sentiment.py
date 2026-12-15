# -*- coding: utf-8 -*-
"""兼容层：`tourmind.absa.sentiment` → `absa.rules`（同一个模块对象，改 patch 也同步生效）。"""

import sys

from absa import rules as _rules

sys.modules[__name__] = _rules