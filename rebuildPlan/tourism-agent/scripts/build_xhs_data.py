# -*- coding: utf-8 -*-
"""把小红书笔记（spider 清洗产物）按云南 POI 词典命中，生成 agent 数据层两张表。

输出：
  data/xhs_notes.csv  笔记行（对齐 review 契约 + 小红书字段，is_synthetic_meta=0）
  data/xhs_poi.csv    POI 级聚合（count/热度/负面计数，供推荐与差评挖掘）

数据来源：D:/develop/homework/spider/data/raw/xhs.csv（已有清洗产物，不联网）。
"""
import csv, re, json
from pathlib import Path

XHS_SRC = Path(r"D:\develop\homework\spider\data\raw\xhs.csv")
OUT_DIR = Path(__file__).resolve().parent.parent / "data"

# ---------------- POI 词典：名称 -> (规范化名, 类别, 地州) ----------------
POIS = [
    ("昆明", "travel", "昆明"), ("滇池", "travel", "昆明"), ("翠湖", "travel", "昆明"),
    ("西山", "travel", "昆明"), ("石林", "travel", "昆明"), ("昆明植物园", "travel", "昆明"),
    ("云南省博物馆", "travel", "昆明"), ("云南大学", "travel", "昆明"), ("斗南", "travel", "昆明"),
    ("抚仙湖", "travel", "玉溪"), ("玉溪", "travel", "玉溪"),
    ("大理", "travel", "大理"), ("洱海", "travel", "大理"), ("苍山", "travel", "大理"),
    ("双廊", "travel", "大理"), ("喜洲", "travel", "大理"), ("沙溪", "travel", "大理"),
    ("丽江", "travel", "丽江"), ("玉龙雪山", "travel", "丽江"), ("束河", "travel", "丽江"),
    ("泸沽湖", "travel", "丽江"), ("虎跳峡", "travel", "丽江"),
    ("香格里拉", "travel", "迪庆"), ("梅里雪山", "travel", "迪庆"), ("普达措", "travel", "迪庆"),
    ("雨崩", "travel", "迪庆"), ("独克宗", "travel", "迪庆"),
    ("西双版纳", "travel", "西双版纳"), ("告庄", "travel", "西双版纳"),
    ("腾冲", "travel", "保山"), ("和顺", "travel", "保山"),
    ("芒市", "travel", "德宏"), ("瑞丽", "travel", "德宏"),
    ("建水", "travel", "红河"), ("元阳", "travel", "红河"), ("红河", "travel", "红河"),
    ("普者黑", "travel", "文山"), ("文山", "travel", "文山"),
    ("普洱", "travel", "普洱"), ("丙中洛", "travel", "怒江"), ("怒江", "travel", "怒江"),
    ("楚雄", "travel", "楚雄"), ("昭通", "travel", "昭通"), ("曲靖", "travel", "曲靖"),
    ("临沧", "travel", "临沧"), ("保山", "travel", "保山"),
]
POI_ORDER = sorted(set(n for n, _, _ in POIS), key=len, reverse=True)  # 长名优先
CAT = {n: c for n, c, _ in POIS}
REG = {n: r for n, _, r in POIS}

NEG_KW = ("避雷", "踩雷", "后悔", "别去", "不推荐", "差评", "坑", "失望", "劝退",
          "不值得", "黑店", "宰客", "被骗", "吐槽", "翻车", "拔草", "避坑", "下头")


def hit_poi(text: str):
    for name in POI_ORDER:
        if name in text:
            return name
    return None


def main():
    rows = []
    with XHS_SRC.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            rows.append(r)

    notes, poi_stats = [], {}
    for r in rows:
        text = ((r.get("title") or "") + " " + (r.get("post_text") or "")).strip()
        poi = hit_poi(text)
        if not poi:
            continue
        note_id = r.get("note_id") or ""
        cat = r.get("vertical") or CAT.get(poi, "travel")
        liked = int(float(r.get("liked_count") or 0))
        collected = int(float(r.get("collected_count") or 0))
        comments = int(float(r.get("comments_count") or 0))
        shared = int(float(r.get("shared_count") or 0))
        neg = 1 if any(k in text for k in NEG_KW) else 0

        notes.append({
            "note_id": note_id, "object_name": poi, "category": cat,
            "region": REG.get(poi, "云南"), "published_at": r.get("published_at", ""),
            "text": text, "liked_count": liked, "collected_count": collected,
            "comments_count": comments, "shared_count": shared,
            "ip_province": r.get("ip_province", ""), "note_url": r.get("note_url", ""),
            "negative_flag": neg, "source": "xhs_notes", "is_synthetic_meta": 0,
        })
        s = poi_stats.setdefault(poi, {"count": 0, "neg": 0, "liked": 0, "cat": cat})
        s["count"] += 1
        s["neg"] += neg
        s["liked"] += liked

    # 保留额外字段：search_keyword 不计入，正文省略过长
    out_path = OUT_DIR / "xhs_notes.csv"
    with out_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(notes[0].keys()))
        w.writeheader()
        w.writerows(notes)

    poi_rows = []
    for name, s in sorted(poi_stats.items(), key=lambda kv: (-kv[1]["count"], -kv[1]["liked"])):
        poi_rows.append({
            "poi_id": f"XHS-{name}", "name": name, "category": s["cat"],
            "region": REG.get(name, "云南"), "note_count": s["count"],
            "liked_sum": s["liked"], "negative_count": s["neg"],
            "negative_ratio": round(s["neg"] / max(s["count"], 1) * 100, 1),
            "heat": round(s["count"] * 1.0 + s["liked"] / 100.0, 2),
            "is_synthetic_meta": 0,
        })
    poi_path = OUT_DIR / "xhs_poi.csv"
    with poi_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(poi_rows[0].keys()))
        w.writeheader()
        w.writerows(poi_rows)

    print("notes", len(notes), "->", out_path)
    print("pois", len(poi_rows), "->", poi_path)
    print("top10:", [(p["name"], p["note_count"], p["negative_count"]) for p in poi_rows[:10]])


if __name__ == "__main__":
    main()
