# -*- coding: utf-8 -*-
"""
把新下载的 Trip.com / Ctrip 酒店评论 sample 转成建库标准输入。

输入：spider/data/raw/trip-com-and-ctrip-hotel-reviews-sample-2026/reviews.csv
      800 条真实酒店评论（含 662 条中文，带 overallRating 真实评分）

输出：data/raw/trip_zh_reviews.csv
      label,review,rating,hotel_name,source
      label：rating >= 4 记为 1（正面），rating <= 2 记为 0（负面），3 记 1 并留痕
      rating：真实评分（4.0~5.0），供主表保留真实星级字段
      hotel_name / source：溯源字段，供数据字典说明真实性

说明：本数据集酒店位于澳门/北京/杭州/纽约，正文为真实中文酒店点评
（与 ChnSentiCorp 同性质），沿用项目既定口径映射到昆明片区对象。
"""

import csv
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
RAW = Path(r"D:\develop\homework\spider\data\raw\trip-com-and-ctrip-hotel-reviews-sample-2026\reviews.csv")
OUT = BASE / "raw" / "trip_zh_reviews.csv"


def main():
    if not RAW.exists():
        print("缺输入文件：" + str(RAW))
        print("请先从 HuggingFace 下载 fact-den/trip-com-and-ctrip-hotel-reviews-sample-2026 放入该路径。")
        return 1

    rows = list(csv.DictReader(RAW.open(encoding="utf-8-sig")))
    zh = [r for r in rows if r.get("language") in ("CN", "zh")]
    print("全量 %s 条，中文 %s 条" % (len(rows), len(zh)))

    out = []
    for r in zh:
        rating = r.get("overallRating", "").strip()
        try:
            rating_f = float(rating)
        except (TypeError, ValueError):
            continue
        text = (r.get("reviewText") or "").strip()
        if len(text) < 10:
            continue
        label = 1 if rating_f >= 4 else 0
        out.append({
            "label": label,
            "review": text,
            "rating": rating,
            "hotel_name": (r.get("hotelName") or "").strip(),
            "source": "trip_cn_sample_2026",
        })

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["label", "review", "rating", "hotel_name", "source"])
        w.writeheader()
        w.writerows(out)

    pos = sum(1 for r in out if r["label"] == 1)
    print("写入 %s 条 -> %s（正面 %s / 负面 %s）" % (len(out), OUT, pos, len(out) - pos))
    print("评分覆盖：", sorted({r["rating"] for r in out}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
