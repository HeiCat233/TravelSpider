# -*- coding: utf-8 -*-
"""
构建昆明文旅评论开发数据集。

输入：data/raw/ChnSentiCorp_htl_all.csv
      真实中文酒店评论 7,766 条（携程酒店点评，谭松波整理，label 1=正面 0=负面）
      data/raw/trip_zh_reviews.csv
      新下载 Trip.com/携程 sample 的中文评论 625 条（真实评分 4~5 星）并入正样本

输出：
  data/kunming_reviews.csv    评论主表（正文真实，对象/时间/星级为规则生成）
  data/aspects_baseline.csv   关键词规则抽出的方面级结果（弱标注基线，非人工真值）
  data/objects.csv            对象维表（片区/类别/区域/评论量/负面量）
  data/data_dictionary.md     字段说明与数据来源声明

注意：本脚本产生的对象归属、时间、星级均为合成字段，仅用于跑通系统与联调，
正式实验必须替换为真实采集的昆明景点/酒店评论。
"""

import csv
import random
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent
RAW = BASE / "raw" / "ChnSentiCorp_htl_all.csv"
SEED = 20261207

# ---------------------------------------------------------------- 对象定义
# 名称为"片区 + 业态"的描述性说法，不是具体商户；区域取自昆明真实行政区
OBJECTS = [
    # name,                  category, region,  negative_ratio, trend
    ("翠湖片区酒店",          "酒店", "五华区", 0.18, "stable"),
    ("南屏街片区酒店",        "酒店", "五华区", 0.31, "rising"),
    ("昆明站片区酒店",        "酒店", "官渡区", 0.42, "stable"),
    ("长水机场片区酒店",      "酒店", "官渡区", 0.36, "improving"),
    ("滇池路片区酒店",        "酒店", "西山区", 0.22, "stable"),
    ("西山脚下民宿",          "酒店", "西山区", 0.27, "spike"),
    ("北辰片区酒店",          "酒店", "盘龙区", 0.15, "stable"),
    ("世博园片区酒店",        "酒店", "盘龙区", 0.20, "stable"),
    ("呈贡大学城酒店",        "酒店", "呈贡区", 0.24, "stable"),
    ("石林景区周边民宿",      "酒店", "石林县", 0.33, "rising"),
]

MONTHS = []
y, m = 2025, 1
while (y, m) <= (2026, 11):
    MONTHS.append((y, m))
    m += 1
    if m > 12:
        m = 1
        y += 1

# ---------------------------------------------------------------- 方面词典
ASPECT_KEYWORDS = {
    "价格": ["价格", "价钱", "性价比", "房费", "收费", "贵", "便宜", "划算", "不值", "加价", "费用", "消费"],
    "服务": ["服务", "态度", "前台", "服务员", "接待", "热情", "冷漠", "办理", "入住", "退房", "客服"],
    "卫生": ["卫生", "干净", "脏", "异味", "臭味", "清洁", "打扫", "床单", "毛巾", "被套", "灰尘", "虫子"],
    "交通": ["交通", "位置", "地铁", "公交", "打车", "停车", "偏远", "难找", "出行", "距离", "交通便利"],
    "餐饮": ["早餐", "餐饮", "餐厅", "吃饭", "菜品", "食物", "自助餐", "味道", "送餐"],
    "设施": ["房间", "设施", "空调", "热水", "电视", "网络", "wifi", "WiFi", "隔音", "床", "卫生间",
             "洗手间", "电梯", "泳池", "健身房", "水压"],
    "环境": ["环境", "安静", "吵", "噪音", "景色", "景观", "周边", "绿化", "氛围", "装修", "陈旧"],
}

POS_WORDS = ["不错", "满意", "干净", "方便", "热情", "舒适", "值得", "推荐", "很棒", "赞",
             "漂亮", "宽敞", "划算", "实惠", "安静", "贴心", "优秀", "喜欢", "丰富", "好"]
NEG_WORDS = ["差", "失望", "脏", "吵", "贵", "难找", "不满", "糟糕", "简陋", "陈旧",
             "破", "坑", "不值", "拥挤", "排队", "难受", "异味", "麻烦", "冷漠", "敷衍",
             "太小", "太差", "不行", "老旧", "潮湿", "隔音不好"]

SENT_SPLIT = "。！？；!?;\n"


def split_sentences(text):
    out, buf = [], ""
    for ch in text:
        if ch in SENT_SPLIT:
            if buf.strip():
                out.append(buf.strip())
            buf = ""
        else:
            buf += ch
    if buf.strip():
        out.append(buf.strip())
    return out


def polarity_of(sentence, fallback):
    """分句极性：正负词计分，全为 0 时回退到整体标签。"""
    pos = neg = 0
    for w in POS_WORDS:
        idx = sentence.find(w)
        while idx != -1:
            # 简单否定处理："不干净""没热水"
            negated = idx > 0 and sentence[idx - 1] in "不没无别"
            if negated:
                neg += 1
            else:
                pos += 1
            idx = sentence.find(w, idx + len(w))
    for w in NEG_WORDS:
        if w in sentence:
            neg += 1
    if pos > neg:
        return "正面"
    if neg > pos:
        return "负面"
    return fallback


def month_weights(trend, n):
    """给不同趋势对象生成月份权重，让趋势分析有真实的形状可看。"""
    if trend == "stable":
        return [1.0] * n
    if trend == "rising":
        return [0.4 + 1.6 * (i / (n - 1)) for i in range(n)]
    if trend == "improving":
        return [1.8 - 1.4 * (i / (n - 1)) for i in range(n)]
    if trend == "spike":
        w = [0.35] * n
        for i in range(n - 2, n):
            w[i] = 4.0
        return w
    return [1.0] * n


def main():
    random.seed(SEED)

    rows = []
    for path in (RAW, BASE / "raw" / "trip_zh_reviews.csv"):
        if not path.exists():
            continue
        src_name = "trip_cn_sample_2026" if "trip" in path.name else "ChnSentiCorp_htl_all"
        with path.open(encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                text = (r.get("review") or "").strip()
                lab = (r.get("label") or "").strip()
                if lab not in ("0", "1"):
                    continue
                if not (10 <= len(text) <= 600):
                    continue
                rows.append({"text": text, "label": int(lab), "source": src_name})

    # 去重（按正文）
    seen, uniq = set(), []
    for r in rows:
        if r["text"] in seen:
            continue
        seen.add(r["text"])
        uniq.append(r)
    rows = uniq

    pos = [r for r in rows if r["label"] == 1]
    neg = [r for r in rows if r["label"] == 0]
    random.shuffle(pos)
    random.shuffle(neg)

    # 按对象的目标负面占比分配
    total_target = len(rows)
    plans = []
    for name, cat, region, ratio, trend in OBJECTS:
        share = 1 / len(OBJECTS)
        n_neg = int(total_target * share * ratio)
        n_pos = int(total_target * share * (1 - ratio))
        plans.append([name, cat, region, ratio, trend, n_neg, n_pos])

    # 若配额超出可用量，按比例缩放
    need_neg = sum(p[5] for p in plans)
    need_pos = sum(p[6] for p in plans)
    while need_neg > len(neg) or need_pos > len(pos):
        for p in plans:
            p[5] = int(p[5] * 0.95)
            p[6] = int(p[6] * 0.95)
        need_neg = sum(p[5] for p in plans)
        need_pos = sum(p[6] for p in plans)

    reviews, aspects = [], []
    rid = 0
    neg_i = pos_i = 0

    for name, cat, region, ratio, trend, n_neg, n_pos in plans:
        weights = month_weights(trend, len(MONTHS))
        for label, count in ((0, n_neg), (1, n_pos)):
            for _ in range(count):
                src = neg[neg_i] if label == 0 else pos[pos_i]
                if label == 0:
                    neg_i += 1
                else:
                    pos_i += 1

                # 时间：负面按趋势加权，正面均匀分布
                w = weights if label == 0 else [1.0] * len(MONTHS)
                yy, mm = random.choices(MONTHS, weights=w, k=1)[0]
                day = random.randint(1, 28)
                d = date(yy, mm, day)

                # 星级：由整体标签映射（合成字段）
                if label == 1:
                    rating = 5 if random.random() < 0.7 else 4
                else:
                    rating = random.choices([1, 2, 3], weights=[0.30, 0.35, 0.35])[0]

                rid += 1
                cid = f"C{rid:05d}"
                reviews.append({
                    "comment_id": cid,
                    "object_name": name,
                    "category": cat,
                    "region": region,
                    "comment_date": d.isoformat(),
                    "rating": rating,
                    "text": src["text"],
                    "overall_polarity": "正面" if label == 1 else "负面",
                    "source": src["source"],
                    "is_synthetic_meta": 1,
                })

                # 方面级：关键词规则（弱标注基线）
                fallback = "正面" if label == 1 else "负面"
                for sent in split_sentences(src["text"]):
                    hit = [a for a, kws in ASPECT_KEYWORDS.items() if any(k in sent for k in kws)]
                    for a in hit:
                        aspects.append({
                            "comment_id": cid,
                            "object_name": name,
                            "aspect": a,
                            "polarity": polarity_of(sent, fallback),
                            "evidence": sent,
                        })

    random.shuffle(reviews)
    reviews.sort(key=lambda r: r["comment_date"])

    # 写主表
    out_rev = BASE / "kunming_reviews.csv"
    with out_rev.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(reviews[0].keys()))
        w.writeheader()
        w.writerows(reviews)

    out_asp = BASE / "aspects_baseline.csv"
    with out_asp.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["comment_id", "object_name", "aspect", "polarity", "evidence"])
        w.writeheader()
        w.writerows(aspects)

    # 对象维表
    agg = defaultdict(lambda: {"total": 0, "negative": 0})
    for r in reviews:
        agg[r["object_name"]]["total"] += 1
        if r["overall_polarity"] == "负面":
            agg[r["object_name"]]["negative"] += 1
    meta = {o[0]: o for o in OBJECTS}
    out_obj = BASE / "objects.csv"
    with out_obj.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["object_name", "category", "region", "total", "negative", "negative_ratio", "trend_pattern"])
        for name, _, _, _, trend in [(o[0], o[1], o[2], o[3], o[4]) for o in OBJECTS]:
            a = agg[name]
            ratio = round(a["negative"] / a["total"] * 100, 1) if a["total"] else 0
            w.writerow([name, meta[name][1], meta[name][2], a["total"], a["negative"], ratio, trend])

    print(f"评论 {len(reviews)} 条 -> {out_rev}")
    print(f"方面 {len(aspects)} 条 -> {out_asp}")
    print(f"对象 {len(OBJECTS)} 个 -> {out_obj}")
    print(f"正面 {sum(1 for r in reviews if r['overall_polarity']=='正面')} / "
          f"负面 {sum(1 for r in reviews if r['overall_polarity']=='负面')}")


if __name__ == "__main__":
    main()
