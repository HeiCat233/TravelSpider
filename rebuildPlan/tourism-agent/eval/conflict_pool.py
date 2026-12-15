# -*- coding: utf-8 -*-
"""
冲突池导出：两个模型结论不一致的样本。

只做一件事——把 evaluate 阶段产生的行写成 CSV，方便用 Excel 直接翻。
不做判断、不打标签（谁对谁错我们不知道，也不知道才要导出来看）。
"""

import csv
from pathlib import Path

FIELDS = ["review_id", "text", "truth", "overall_a", "overall_b",
          "aspects_a", "aspects_b", "only_a", "only_b", "conflict"]


def export(rows: list[dict], path: Path) -> int:
    """写出有冲突的行，返回条数。"""
    conflicted = [r for r in rows if r.get("conflict")]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in conflicted:
            w.writerow(r)
    return len(conflicted)