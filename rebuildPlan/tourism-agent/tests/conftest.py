# -*- coding: utf-8 -*-
"""pytest 全局配置：把项目根加进 sys.path，所有测试都能 `import tourmind`。"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))