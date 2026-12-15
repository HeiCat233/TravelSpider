# -*- coding: utf-8 -*-
"""
兼容层（P0 期保留，P1 结束后删除）。

原来实验二、实验三共用这里的评测函数与测试集，现在统一搬到 experiments/。
留着这个文件是为了让外部脚本（队友的、我之前的）继续 `from tourmind.exp_common import ...`
不报错，内部全部转发到新位置。
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.datasets import QUERIES                     # noqa: E402,F401
from experiments.metrics import (check_answer, defect_count,   # noqa: E402,F401
                                 fmt_pct, strip_list_no)

__all__ = ["QUERIES", "check_answer", "defect_count", "fmt_pct", "strip_list_no"]