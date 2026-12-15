# -*- coding: utf-8 -*-
"""
节点装饰器。

所有节点都被 safe() 包一层：失败写 warnings 后继续，不让整张图崩。
去掉它会怎样：一个没数据的对象直接把 500 抛给前端，演示现场就废了。
"""

import time


def safe(name: str):
    def deco(fn):
        def inner(state):
            t0 = time.time()
            try:
                out = fn(state) or {}
                out.setdefault("trace", [])
                out["trace"].append({"node": name, "ok": True,
                                     "ms": int((time.time() - t0) * 1000)})
                return out
            except Exception as exc:
                return {
                    "warnings": [f"{name} 执行失败：{str(exc)[:160]}"],
                    "trace": [{"node": name, "ok": False, "err": str(exc)[:160],
                               "ms": int((time.time() - t0) * 1000)}],
                }
        inner.__name__ = name
        return inner
    return deco