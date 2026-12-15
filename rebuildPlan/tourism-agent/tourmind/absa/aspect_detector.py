# -*- coding: utf-8 -*-
"""兼容层：`tourmind.absa.aspect_detector` → `absa.detector`（同一模块对象）。"""

import sys

from absa import detector as _detector

sys.modules[__name__] = _detector