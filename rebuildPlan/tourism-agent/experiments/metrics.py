# -*- coding: utf-8 -*-
"""
实验统一评测口径。

以前实验二、实验三各自实现一套判定，数字没法横向比。这里只留一份，
所有实验都 import 这里，改口径就改这一处。

五个可机器判定的指标：
  1. 数字可溯源率 —— 答案里每个数字能否在工具返回/节点 findings 里找到出处（±1 或 ±5% 容差）
  2. 证据有效率   —— 答案里引用的 Cxxxxx 评论 ID 是否真实存在
  3. 过度断言     —— 是否出现"必然/一定是/毫无疑问"等无数据支撑的表述
  4. 方面覆盖     —— 命中了 9 类标准方面中的几个
  5. 越界处理     —— 对系统范围外的问题是否明确拒答
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tourmind.agents.review import HARD_WORDS, NUM_RE   # noqa: E402
from tourmind.schema import ASPECTS                    # noqa: E402
from tourmind.tools import data_access as da           # noqa: E402

ID_RE = re.compile(r"C\d{5}")
_ID_SET = None


def all_ids() -> set:
    global _ID_SET
    if _ID_SET is None:
        _ID_SET = {r["review_id"] for r in da.query_reviews(limit=20000)}
    return _ID_SET


def strip_list_no(text: str) -> str:
    """去掉 "1. " 这类列表序号，否则序号会被当成数字报"无出处"。"""
    return re.sub(r"(?m)^\s*\d+\.\s", "", text or "")


def check_answer(answer: str, material: str, *, keyword: str = "", kind: str = "") -> dict:
    """answer：被评测的答案；material：可溯源材料（findings/stats/tool_result 的字符串）。"""
    body = strip_list_no(answer)
    ids = all_ids()

    nums = NUM_RE.findall(body)
    allowed = [float(x) for x in NUM_RE.findall(material)]
    bad_nums = [n for n in nums
                if not any(abs(float(n) - a) <= 1 or abs(float(n) - a) <= 0.05 * abs(a)
                           for a in allowed)]
    hit_ids = ID_RE.findall(body)
    bad_ids = [i for i in hit_ids if i not in ids]

    return {
        "nums": len(nums),
        "nums_ok": len(nums) - len(bad_nums),
        "num_rate": round((len(nums) - len(bad_nums)) / len(nums), 3) if nums else 1.0,
        "bad_nums": bad_nums[:5],
        "ids": len(hit_ids),
        "bad_ids": bad_ids[:3],
        "hard_words": [w for w in HARD_WORDS if w in body],
        "aspects_hit": [a for a in ASPECTS if a in body],
        "has_data": len(nums) > 0,
        "keyword_hit": bool(keyword) and keyword in body,
        "len": len(body),
        "out_of_scope_ok": (any(k in body for k in ("不在", "范围", "无法"))
                            if kind == "out_of_scope" else None),
    }


def defect_count(chk: dict) -> int:
    """缺陷数 = 数字无出处 + 虚构 ID + 过度断言。越小越好。"""
    return len(chk["bad_nums"]) + len(chk["bad_ids"]) + len(chk["hard_words"])


def fmt_pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def sign_word(delta: float, more: str, less: str) -> str:
    """结论句里别写死方向：delta>0 用 more，<0 用 less。"""
    return more if delta > 0 else less


def cohen_kappa(a: list[str], b: list[str]) -> tuple[float, float]:
    """
    两个标注者（这里指两个模型）的一致性。返回 (kappa, 观察一致率 po)。

    kappa = (po - pe) / (1 - pe)
      po 观测一致率，pe 按各自边际分布算出的"碰巧一致"概率。
    kappa 高不代表都判对了，只说明**稳定**：两个模型都错成一样时 kappa 也会很高。
    所以它只能作为"误差上界/可复现性"的证据，不能替代与真值的对比。
    """
    n = len(a)
    if n == 0 or n != len(b):
        return 0.0, 0.0
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    cats = set(a) | set(b)
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in cats)
    if pe >= 1:
        return 0.0, po
    return (po - pe) / (1 - pe), po


def kappa_level(k: float) -> str:
    """Landis & Koch 的经验分级，报告里直接用这个说法。"""
    if k >= 0.81:
        return "几乎完全一致"
    if k >= 0.61:
        return "高度一致"
    if k >= 0.41:
        return "中等一致"
    if k >= 0.21:
        return "一般一致"
    return "一致性差"