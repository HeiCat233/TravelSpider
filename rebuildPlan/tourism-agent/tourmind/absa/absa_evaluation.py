# -*- coding: utf-8 -*-
"""兼容层：`tourmind.absa.absa_evaluation` → `absa.metrics`（同一模块对象）。"""

import sys

from absa import metrics as _metrics

sys.modules[__name__] = _metrics