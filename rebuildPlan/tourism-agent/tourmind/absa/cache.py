# -*- coding: utf-8 -*-
"""兼容层：`tourmind.absa.cache` → `absa.cache`（同一模块对象）。"""

import sys

from absa import cache as _cache

sys.modules[__name__] = _cache