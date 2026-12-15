# -*- coding: utf-8 -*-
"""
结果审核节点。

三条规则，全部可机器校验，不需要再调一次模型：
  1. 数字对账：答案里出现的每个数字，必须在 findings / stats 里找得到出处
  2. 证据校验：引用的 review_id 必须真实存在于数据表
  3. 措辞校验：没有数据支撑的确定性表述（"必然""一定""绝对"）要标出来

审核不通过不阻断流程，只写 warnings —— 前端把 warnings 显示成黄色提示，
这比让整条链路返回失败更有用。成本约 0.5s/次、0 token，是这套系统里最便宜的保险。
"""

import re
import time

from data_layer import get_repository

NUM_RE = re.compile(r"\d+(?:\.\d+)?")
HARD_WORDS = ("必然", "一定是", "肯定是", "毫无疑问", "绝对", "根本原因就是", "唯一原因")


def review_node(state) -> dict:
    t0 = time.time()
    answer = state.get("answer", "")
    warnings = []

    # 1. 数字对账（先去掉 "1. " 这类列表序号，再允许 ±1 的舍入误差）
    material = str(state.get("findings")) + str(state.get("stats"))
    allowed = [float(x) for x in NUM_RE.findall(material)]

    body = re.sub(r"(?m)^\s*\d+\.\s", "", answer)
    missing = []
    for n in NUM_RE.findall(body):
        v = float(n)
        if not any(abs(v - a) <= 1 or abs(v - a) <= 0.05 * abs(a) for a in allowed):
            missing.append(n)
    if missing:
        warnings.append(f"答案中有 {len(missing)} 个数字在统计结果里找不到出处："
                        f"{'、'.join(missing[:5])}")

    # 2. 证据真实性
    evidence = state.get("evidence_reviews") or []
    if evidence:
        rows = {r["review_id"] for r in get_repository().query_reviews(limit=20000)}
        bad = [e["review_id"] for e in evidence if e["review_id"] not in rows]
        if bad:
            warnings.append(f"引用了 {len(bad)} 条不存在的评论：{'、'.join(bad[:3])}")

    # 3. 过度断言
    hard = [w for w in HARD_WORDS if w in answer]
    if hard:
        warnings.append(f"出现无数据支撑的确定性表述：{'、'.join(hard)}，建议改为“可能/初步判断”")

    return {"warnings": warnings,
            "trace": [{"node": "review", "ok": not warnings,
                       "checks": 3, "warnings": len(warnings),
                       "ms": int((time.time() - t0) * 1000)}]}