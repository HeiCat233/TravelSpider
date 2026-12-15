# -*- coding: utf-8 -*-
import csv
import collections
from pathlib import Path

base = Path(__file__).resolve().parent

print("=== 对象维表 ===")
for r in csv.DictReader((base / "objects.csv").open(encoding="utf-8-sig")):
    print("{:<16}{:<8}总{:>5} 负{:>5} {:>5}% {}".format(
        r["object_name"], r["region"], r["total"], r["negative"],
        r["negative_ratio"], r["trend_pattern"]))

print("\n=== 方面分布（关键词基线）===")
c, p = collections.Counter(), collections.Counter()
for r in csv.DictReader((base / "aspects_baseline.csv").open(encoding="utf-8-sig")):
    c[r["aspect"]] += 1
    if r["polarity"] == "负面":
        p[r["aspect"]] += 1
for a, n in c.most_common():
    print("{:<6}{:>7}  负面{:>6} ({:.0f}%)".format(a, n, p[a], p[a] / n * 100))

print("\n=== 抽样评论 ===")
rows = list(csv.DictReader((base / "kunming_reviews.csv").open(encoding="utf-8-sig")))
for r in rows[:4]:
    print(r["comment_id"], r["object_name"], r["comment_date"], r["rating"],
          r["overall_polarity"], "|", r["text"][:50])

print("\n=== 月度趋势（石林景区周边民宿 负面数）===")
cnt = collections.Counter()
for r in rows:
    if r["object_name"] == "石林景区周边民宿" and r["overall_polarity"] == "负面":
        cnt[r["comment_date"][:7]] += 1
for m in sorted(cnt)[-8:]:
    print(m, cnt[m])