# -*- coding: utf-8 -*-
"""基础设施层：模型客户端、token 记账。不依赖业务，业务都依赖它。"""

from core import llm

__all__ = ["llm"]