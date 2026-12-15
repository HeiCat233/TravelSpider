# -*- coding: utf-8 -*-
"""
路由：按 plan 顺序找下一个节点。

两个必须守住的点：
  1. 已执行过的节点要跳过（靠 trace 判断），否则 trend↔issue 会互相回跳，
     实测跑出过 10007 层递归的 GraphRecursionError
  2. 被 disable 掉的节点直接跳过，整条路线都不可用时退到最后一个可用节点，
     保证消融实验里任何组合都能跑到 END
"""


def _router(candidates: tuple, enabled: set):
    def route(state):
        plan = state.get("plan") or []
        done = {t.get("node") for t in (state.get("trace") or [])}
        for name in plan:
            if name in candidates and name not in done and name in enabled:
                return name
        avail = [c for c in candidates if c in enabled]
        return avail[-1] if avail else candidates[-1]
    return route