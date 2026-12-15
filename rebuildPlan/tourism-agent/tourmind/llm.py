# -*- coding: utf-8 -*-
"""
兼容层：`tourmind.llm` 与 `core.llm` 是**同一个模块对象**。

为什么不用简单 re-export：测试里 `monkeypatch.setattr(llm, "is_live", ...)` 必须真正
影响业务代码的判断，如果这里只是复制一份函数，patch 会打在副本上，业务照样调模型。
所以直接把自身替换成 core.llm：身份、usage 计数、patch 全部共享。
"""

import sys

from core import llm as _llm

sys.modules[__name__] = _llm