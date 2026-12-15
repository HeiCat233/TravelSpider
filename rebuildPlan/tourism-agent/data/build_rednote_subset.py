# -*- coding: utf-8 -*-
"""
把外部小红书笔记转成项目可测试的评论格式（外部效度验证用，不进主数据集）。

输入：rednote_notes.csv（21 列，多垂类混合样本）
输出：data/rednote_travel.csv —— 与主表同款 10 列 + 3 个溯源列

处理规则：
  1. 只取 vertical == "travel"（1,402 条），其余垂类与文旅无关
  2. 正文 = 标题 + 正文（标题常承载核心观点），去掉话题标签、@提及、链接
  3. 长度 30–600 字（与主数据集 10–600 口径接近，下限抬高因为攻略帖前 10 字没信息）
  4. 按正文去重
  5. object_name 用景点关键词匹配；匹配不到但提到昆明记为「昆明（景点未指明）」

注意：**没有情感标签**。overall_polarity 留空，不做准确率评估，只做方面覆盖检查。
"""

import csv
import re
from collections import Counter
from pathlib import Path

SRC = Path(r"D:\WeChatFiles\xwechat_files\wxid_d5e94vi3mm5d22_6fff\msg\file\2026-12\rednote_notes.csv")
OUT = Path(__file__).resolve().parent / "rednote_travel.csv"

# 昆明真实景点/片区关键词，命中即归属该对象
SPOTS = [
    ("石林景区", ("石林",)),
    ("滇池·海埂大坝", ("滇池", "海埂")),
    ("翠湖公园", ("翠湖",)),
    ("西山龙门", ("西山", "龙门")),
    ("云南民族村", ("民族村",)),
    ("世博园", ("世博园",)),
    ("阳宗海", ("阳宗海",)),
    ("宜良九乡", ("九乡", "宜良")),
    ("长水机场片区", ("长水机场",)),
    ("昆明站片区", ("昆明站",)),
    ("南屏街片区", ("南屏街",)),
    ("呈贡大学城", ("呈贡", "大学城")),
]

# 去掉话题标签、@提及、纯链接
RE_TAG = re.compile(r"#[^#\[\]]{1,30}\[话题\]#|#[^#\s]{1,30}#")
RE_AT = re.compile(r"@[\w\u4e00-\u9fa5]{1,20}")
RE_URL = re.compile(r"https?://\S+")
RE_SPACE = re.compile(r"[ \t\u3000]+")


def clean_text(title: str, body: str) -> str:
    t = (title or "").strip()
    b = (body or "").strip()
    text = f"{t}。{b}" if t and t not in b else b
    for pat in (RE_TAG, RE_AT, RE_URL):
        text = pat.sub(" ", text)
    text = RE_SPACE.sub(" ", text)
    text = re.sub(r"\s*\n\s*", " ", text).strip()
    return text


def pick_object(text: str) -> str:
    for name, kws in SPOTS:
        if any(k in text for k in kws):
            return name
    if "昆明" in text:
        return "昆明（景点未指明）"
    if "云南" in text:
        return "云南其他地区"
    return "其他地区"


def main():
    with SRC.open(encoding="utf-8-sig") as f:
        raw = list(csv.DictReader(f))

    rows, seen = [], set()
    for r in raw:
        if (r.get("vertical") or "") != "travel":
            continue
        text = clean_text(r.get("title"), r.get("post_text"))
        if not (30 <= len(text) <= 600):
            continue
        if text in seen:
            continue
        seen.add(text)
        rows.append({
            "comment_id": "R" + (r.get("note_id") or "")[:12],
            "object_name": pick_object(text),
            "category": "笔记",
            "region": r.get("ip_province") or "",
            "comment_date": (r.get("published_at") or "")[:10],
            "rating": "",
            "text": text,
            "overall_polarity": "",          # 无标签，刻意留空
            "source": "rednote_travel",
            "is_synthetic_meta": 0,
            "liked_count": r.get("liked_count") or "",
            "note_url": r.get("note_url") or "",
            "search_keyword": r.get("search_keyword") or "",
        })

    rows.sort(key=lambda x: x["comment_date"])
    with OUT.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    obj = Counter(r["object_name"] for r in rows)
    km = sum(1 for r in rows if r["object_name"] not in ("云南其他地区", "其他地区"))
    print(f"travel 原 {sum(1 for r in raw if r.get('vertical')=='travel')} 条 -> 清洗后 {len(rows)} 条")
    print(f"涉及昆明景点/片区的笔记：{km} 条")
    print("对象分布：", obj.most_common(10))
    print("平均长度：", round(sum(len(r['text']) for r in rows) / len(rows), 1))
    print("日期范围：", rows[0]["comment_date"], "~", rows[-1]["comment_date"])
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()