# -*- coding: utf-8 -*-
"""兼容层：`tourmind.absa.extractor` → `absa.service`（同一模块对象）。"""

import sys

from absa import service as _service

sys.modules[__name__] = _service