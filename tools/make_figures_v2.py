# -*- coding: utf-8 -*-
"""报告图表生成器 v2：云南文旅（小红书笔记）全部数据图。"""
from __future__ import annotations
import json
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from wordcloud import WordCloud

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "outputs" / "figures"
FIG.mkdir(parents=True, exist_ok=True)

plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 110

C_MAIN, C_ACC, C_POS, C_NEU, C_NEG = "#2f6db3", "#e8833a", "#4c9f70", "#c8b273", "#c0504d"
C_GRID = "#d8d8d8"
PALETTE = ["#2f6db3", "#e8833a", "#4c9f70", "#8e6fb3", "#c0504d"]


def save(fig, name):
    fig.savefig(FIG / f"{name}.png", dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("  ", name)


def agg(name):
    return json.loads((ROOT / "data" / "processed" / "agg" / f"{name}.json").read_text(encoding="utf-8"))


def reviews():
    path = ROOT / "data" / "processed" / "reviews_clean.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def box(ax, x, y, w, h, text, fc="#eaf1f8", ec=C_MAIN, fs=9.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.015", fc=fc, ec=ec, lw=1.4))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, weight="bold", color="#1f3a57")


def arrow(ax, a, b, color="#5a5a5a", ls="-"):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=14, color=color, lw=1.4, linestyle=ls, shrinkA=2, shrinkB=2))


def fig01():
    fig, ax = plt.subplots(figsize=(9.4, 5.6))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    layers = [
        (0.78, "数据源层", "小红书 · 旅行垂类 + 美食垂类（云南文旅）", "#f5ede1", "#a97c3f"),
        (0.60, "采集层  collector/", "限速请求 · 优先队列 · 断点续爬 · robots 校验", "#eaf1f8", C_MAIN),
        (0.42, "处理层  processing/", "归一清洗 · SimHash/Jaccard 去重 · 情感 · TF-IDF · K-Means", "#eaf1f8", C_MAIN),
        (0.24, "展示层  web/", "Flask 只读 API · ECharts 五页联动 · 预聚合 JSON", "#e9f3ec", C_POS),
    ]
    for y, t, d, fc, ec in layers:
        box(ax, 0.08, y, 0.66, 0.11, f"{t}\n{d}", fc=fc, ec=ec)
    for y in (0.71, 0.53, 0.35):
        arrow(ax, (0.41, y + 0.01), (0.41, y - 0.01))
    ax.text(0.41, 0.965, "数据源层 -> 采集层 -> 处理层 -> 展示层", ha="center", fontsize=10.5, weight="bold", color="#1f3a57")
    box(ax, 0.80, 0.24, 0.15, 0.65, "安全层\nsecurity/\n\nHTTPS 自签\nAES-256-GCM\nJWT 双角色\n限流\n审计日志", fc="#f8ecec", ec=C_NEG, fs=9)
    arrow(ax, (0.745, 0.565), (0.80, 0.565), color=C_NEG, ls="--")
    arrow(ax, (0.745, 0.295), (0.80, 0.295), color=C_NEG, ls="--")
    ax.text(0.41, 0.06, "落盘：data/raw (JSONL) -> data/processed (清洗 + 聚合) -> 前端只读", ha="center", fontsize=9, color="#5a5a5a")
    save(fig, "fig01_architecture")


def fig02():
    fig, ax = plt.subplots(figsize=(9.6, 4.6))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    steps = [
        (0.02, "搜索关键词\n旅行 / 美食\n云南文旅"),
        (0.21, "笔记列表页\n候选索引\n去重入队"),
        (0.40, "调度器\n优先队列 + visited\n断点续爬"),
        (0.59, "详情页解析\n__INITIAL_STATE__\nDOM 降级"),
        (0.78, "落盘\nJSONL + manifest\n失败即 0 行"),
    ]
    for x, t in steps:
        box(ax, x, 0.55, 0.18, 0.22, t, fs=9)
    for x in (0.20, 0.39, 0.58, 0.77):
        arrow(ax, (x, 0.66), (x + 0.01, 0.66))
    box(ax, 0.22, 0.16, 0.50, 0.13, "失败语义：blocked / parse_failed / network_error -> 0 行\nSourceResult 强约束，不允许占位数据", fc="#f8ecec", ec=C_NEG, fs=9)
    ax.text(0.5, 0.93, "采集主流程：搜索 -> 列表 -> 详情 -> 抽取", ha="center", fontsize=10.5, weight="bold", color="#1f3a57")
    ax.text(0.5, 0.04, "默认 dry-run（零网络）；--live 显式开启后才发请求", ha="center", fontsize=9, color="#5a5a5a")
    save(fig, "fig02_crawl_flow")


def fig03():
    q = json.loads((ROOT / "data" / "processed" / "quality_report.json").read_text(encoding="utf-8"))
    names = ["进入清洗", "去除过短", "去除广告", "去重后保留"]
    values = [
        q["input_rows"],
        q["input_rows"] - q["dropped_too_short"],
        q["input_rows"] - q["dropped_too_short"] - q["dropped_noise"],
        q["kept"],
    ]
    colors = ["#2f6db3", "#5b8fc4", "#7aa8d4", "#4c9f70"]
    fig, ax = plt.subplots(figsize=(8.6, 4.0))
    for i, (name, value, color) in enumerate(zip(names, values, colors)):
        ax.barh(len(names) - 1 - i, value, height=0.62, color=color, alpha=0.9)
        ax.text(value + 25, len(names) - 1 - i, f"{value:,}", va="center", fontsize=10)
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels(names[::-1], fontsize=10)
    ax.set_xlabel("笔记条数")
    ax.set_xlim(0, q["input_rows"] * 1.12)
    ax.grid(axis="x", color=C_GRID, lw=0.6, alpha=0.6)
    ax.set_axisbelow(True)
    ax.set_title(f"清洗漏斗：{q['input_rows']:,} -> {q['kept']:,} 条（保留 {q['kept']/q['input_rows']*100:.2f}%）", fontsize=11.5)
    save(fig, "fig03_funnel")


def fig04():
    lens = np.array([len(r["text"]) for r in reviews()])
    fig, ax = plt.subplots(figsize=(8.6, 4.0))
    ax.hist(lens, bins=50, color=C_MAIN, alpha=0.85, edgecolor="white", lw=0.4)
    ax.axvline(float(lens.mean()), color=C_ACC, lw=1.6, ls="--", label=f"均值 {lens.mean():.1f} 字")
    ax.axvline(float(np.median(lens)), color=C_POS, lw=1.6, ls=":", label=f"中位数 {np.median(lens):.0f} 字")
    ax.set_xlabel("清洗后文本长度（字符）")
    ax.set_ylabel("笔记条数")
    ax.legend(frameon=False)
    ax.grid(axis="y", color=C_GRID, lw=0.6, alpha=0.6)
    ax.set_axisbelow(True)
    ax.set_title(f"笔记文本长度分布（n={len(lens):,}）", fontsize=11.5)
    save(fig, "fig04_length_hist")


def fig05():
    years = Counter(r["date"][:4] for r in reviews() if r["date"])
    ys = sorted(years)
    vals = [years[y] for y in ys]
    fig, ax = plt.subplots(figsize=(8.6, 4.0))
    bars = ax.bar(ys, vals, color=C_MAIN, alpha=0.85)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 20, f"{v:,}", ha="center", fontsize=9)
    ax.set_ylabel("笔记条数")
    ax.set_xlabel("发布年份")
    ax.grid(axis="y", color=C_GRID, lw=0.5, alpha=0.5)
    ax.set_axisbelow(True)
    ax.set_title("笔记发布时间分布（按年）", fontsize=11.5)
    save(fig, "fig05_date_dist")


def fig06():
    rows = reviews()
    food = [len(r["text"]) for r in rows if r["category"] == "food"]
    travel = [len(r["text"]) for r in rows if r["category"] == "travel"]
    fig, ax = plt.subplots(figsize=(8.6, 4.2))
    bp = ax.boxplot([food, travel], labels=[f"美食（n={len(food):,}）", f"旅行（n={len(travel):,}）"], patch_artist=True, showfliers=False)
    for patch, color in zip(bp["boxes"], [C_ACC, C_MAIN]):
        patch.set_facecolor(color)
        patch.set_alpha(0.75)
    ax.set_ylabel("文本长度（字符）")
    ax.grid(axis="y", color=C_GRID, lw=0.5, alpha=0.5)
    ax.set_axisbelow(True)
    ax.set_title("内容长度分布（按品类）", fontsize=11.5)
    save(fig, "fig06_length_dist")


def fig07():
    cats = agg("overview")["category_counts"]
    labels = {"food": "美食", "travel": "旅行"}
    names = [labels.get(k, k) for k in cats]
    vals = list(cats.values())
    fig, ax = plt.subplots(figsize=(6.6, 5.0))
    ax.pie(vals, labels=[f"{n}\n{v:,}" for n, v in zip(names, vals)], autopct="%1.1f%%", startangle=90,
           colors=[C_ACC, C_MAIN], textprops={"fontsize": 10}, wedgeprops={"ec": "white", "lw": 1.5})
    ax.set_title("内容品类构成", fontsize=11.5)
    save(fig, "fig07_category")


def fig08():
    rows = [r for r in agg("district")["rows"] if r["district"] not in ("未知", "未标注")][:12]
    names = [r["district"] for r in rows][::-1]
    counts = [r["count"] for r in rows][::-1]
    fig, ax = plt.subplots(figsize=(9.0, 4.6))
    ax.barh(names, counts, color=C_MAIN, alpha=0.85)
    for i, c in enumerate(counts):
        ax.text(c + 3, i, f"{c:,}", va="center", fontsize=9)
    ax.set_xlabel("笔记条数")
    ax.set_xlim(0, max(counts) * 1.18)
    ax.grid(axis="x", color=C_GRID, lw=0.5, alpha=0.5)
    ax.set_axisbelow(True)
    ax.set_title("客源地 Top 12（剔除未公开属地）", fontsize=11.5)
    save(fig, "fig08_province")


def fig09():
    m = agg("overview")["monthly"]
    months = [x["month"] for x in m]
    counts = [x["count"] for x in m]
    fig, ax = plt.subplots(figsize=(11.5, 4.2))
    ax.bar(months, counts, color=C_MAIN, alpha=0.8)
    ax.set_ylabel("笔记条数")
    ax.tick_params(axis="x", labelrotation=90, labelsize=7.5)
    ax.grid(axis="y", color=C_GRID, lw=0.5, alpha=0.5)
    ax.set_axisbelow(True)
    peak = max(range(len(counts)), key=lambda i: counts[i])
    ax.annotate(f"峰值 {counts[peak]:,}", (peak, counts[peak]), textcoords="offset points", xytext=(0, 10), ha="center", fontsize=9, color=C_ACC)
    ax.set_title(f"月度笔记量趋势（{len(months)} 个月）", fontsize=11.5)
    save(fig, "fig09_monthly")


def fig10():
    d = agg("sentiment")["distribution"]
    vals = [d.get("positive", 0), d.get("neutral", 0), d.get("negative", 0)]
    fig, ax = plt.subplots(figsize=(6.6, 5.0))
    ax.pie(vals, labels=[f"正面\n{vals[0]:,}", f"中性\n{vals[1]:,}", f"负面\n{vals[2]:,}"], autopct="%1.1f%%",
           colors=[C_POS, C_NEU, C_NEG], startangle=90, textprops={"fontsize": 10}, wedgeprops={"ec": "white", "lw": 1.5})
    ax.set_title("情感三分类占比", fontsize=11.5)
    save(fig, "fig10_sentiment_pie")


def fig11():
    rows = agg("sentiment")["by_poi"][:12][::-1]
    names = [r["poi"] for r in rows]
    pos = np.array([r["positive"] for r in rows])
    neu = np.array([r["neutral"] for r in rows])
    neg = np.array([r["negative"] for r in rows])
    y = np.arange(len(rows))
    fig, ax = plt.subplots(figsize=(9.0, 5.0))
    ax.barh(y, pos, color=C_POS, label="正面")
    ax.barh(y, neu, left=pos, color=C_NEU, label="中性")
    ax.barh(y, neg, left=pos + neu, color=C_NEG, label="负面")
    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=9.5)
    ax.set_xlabel("笔记条数")
    ax.legend(frameon=False, loc="lower right")
    ax.grid(axis="x", color=C_GRID, lw=0.6, alpha=0.6)
    ax.set_axisbelow(True)
    ax.set_title("提及量 Top 12 景点的情感构成", fontsize=11.5)
    save(fig, "fig11_poi_sentiment")


def fig12():
    rows = agg("sentiment")["by_month"]
    months = [r["month"] for r in rows]
    pos = np.array([r.get("positive", 0) for r in rows])
    neu = np.array([r.get("neutral", 0) for r in rows])
    neg = np.array([r.get("negative", 0) for r in rows])
    tot = pos + neu + neg
    rate = [(n / t * 100 if t else 0) for n, t in zip(neg, tot)]
    fig, ax = plt.subplots(figsize=(11.5, 4.4))
    ax.bar(months, pos, color=C_POS, label="正面")
    ax.bar(months, neu, bottom=pos, color=C_NEU, label="中性")
    ax.bar(months, neg, bottom=pos + neu, color=C_NEG, label="负面")
    ax.set_ylabel("笔记条数")
    ax.tick_params(axis="x", labelrotation=90, labelsize=7.5)
    ax2 = ax.twinx()
    ax2.plot(months, rate, color=C_ACC, lw=1.6, label="负面率")
    ax2.set_ylabel("负面率（%）")
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, frameon=False, loc="upper left", fontsize=9)
    ax.grid(axis="y", color=C_GRID, lw=0.5, alpha=0.5)
    ax.set_axisbelow(True)
    ax.set_title("月度情感构成与负面率", fontsize=11.5)
    save(fig, "fig12_month_sentiment")


def fig13():
    kws = agg("keywords")["keywords"][:30]
    words = [k["word"] for k in kws]
    weights = [k["weight"] for k in kws]
    fig, ax = plt.subplots(figsize=(11.5, 4.4))
    ax.bar(words, weights, color=C_MAIN, alpha=0.85)
    ax.set_ylabel("TF-IDF 权重")
    ax.tick_params(axis="x", labelrotation=60, labelsize=9)
    ax.grid(axis="y", color=C_GRID, lw=0.5, alpha=0.5)
    ax.set_axisbelow(True)
    ax.set_title("语料 TF-IDF Top 30 关键词", fontsize=11.5)
    save(fig, "fig13_keywords")


def fig14():
    freq = {k["word"]: k["weight"] for k in agg("keywords")["keywords"]}
    wc = WordCloud(font_path="C:/Windows/Fonts/simhei.ttf", width=1400, height=700,
                   background_color="white", colormap="tab20", max_words=120)
    wc.generate_from_frequencies(freq)
    fig, ax = plt.subplots(figsize=(10.5, 5.2))
    ax.imshow(wc, interpolation="bilinear")
    ax.axis("off")
    ax.set_title("语料关键词词云", fontsize=11.5)
    save(fig, "fig14_wordcloud")


def fig15():
    t = agg("topics")
    cl = t["clusters"]
    labels = [f'簇{c["id"]}  ' + "·".join(x["word"] for x in c["terms"][:3]) for c in cl]
    sizes = [c["size"] for c in cl]
    y = np.arange(len(cl))[::-1]
    fig, ax = plt.subplots(figsize=(9.4, 4.4))
    ax.barh(y, sizes, color=C_MAIN, alpha=0.85)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=9)
    for yy, s in zip(y, sizes):
        ax.text(s + 15, yy, f"{s:,}（{s / t['total'] * 100:.1f}%）", va="center", fontsize=9)
    ax.set_xlabel("簇规模（条）")
    ax.set_xlim(0, max(sizes) * 1.30)
    ax.grid(axis="x", color=C_GRID, lw=0.6, alpha=0.6)
    ax.set_axisbelow(True)
    ax.set_title(f'K-Means 主题簇（k={t["k"]}，惯性 {t["inertia"]:.1f}，n={t["total"]:,}）', fontsize=11.5)
    save(fig, "fig15_clusters")


def fig16():
    t = agg("topics")
    sc = t["scatter"]
    fig, ax = plt.subplots(figsize=(8.4, 6.0))
    for c in t["clusters"]:
        pts = [(p["x"], p["y"]) for p in sc if p["cluster"] == c["id"]]
        if not pts:
            continue
        xs, ys = zip(*pts)
        ax.scatter(xs, ys, s=10, alpha=0.55, color=PALETTE[c["id"] % len(PALETTE)], label=f'簇{c["id"]}（{c["size"]:,}）')
    ax.set_xlabel("PC1")
    ax.set_ylabel("PC2")
    ax.legend(frameon=False, fontsize=9, markerscale=2)
    ax.grid(color=C_GRID, lw=0.5, alpha=0.5)
    ax.set_axisbelow(True)
    ax.set_title("TF-IDF 向量 PCA 降维散点（按主题簇着色）", fontsize=11.5)
    save(fig, "fig16_pca_scatter")


def fig17():
    co = agg("cooccur")
    nodes, links = co["nodes"], co["links"]
    names = [n["name"] for n in nodes]
    val = {n["name"]: n["value"] for n in nodes}
    ang = np.linspace(0, 2 * np.pi, len(names), endpoint=False) + np.pi / 2
    pos = {name: (np.cos(a), np.sin(a)) for name, a in zip(names, ang)}
    fig, ax = plt.subplots(figsize=(10.6, 9.2))
    ax.set_xlim(-1.46, 1.46)
    ax.set_ylim(-1.36, 1.48)
    ax.set_aspect("equal")
    ax.axis("off")
    maxc = max((l["count"] for l in links), default=1)
    for l in links:
        x1, y1 = pos[l["source"]]
        x2, y2 = pos[l["target"]]
        ax.plot([x1, x2], [y1, y2], color="#9aa9b8", lw=0.7 + 4.2 * l["count"] / maxc,
                alpha=0.40, zorder=1, solid_capstyle="round")
    maxv = max(val.values()) or 1
    for name in names:
        x, y = pos[name]
        ax.scatter([x], [y], s=150 + 1000 * np.sqrt(val[name] / maxv), color=C_MAIN,
                   alpha=0.88, zorder=3, edgecolors="white", linewidths=1.2)
        if y > 0.72:
            nx, ny = x * 1.04, y * 1.10
            if x > 0.18:
                ha = "left"
            elif x < -0.18:
                ha = "right"
            else:
                ha = "center"
            va = "bottom"
        elif y < -0.72:
            nx, ny, ha, va = x * 1.05, y * 1.10, "center", "top"
        else:
            nx, ny = x * 1.15, y * 1.10
            ha = "left" if x > 0 else "right"
            va = "center"
        ax.text(nx, ny, name, fontsize=10, ha=ha, va=va, color="#1f3a57",
                weight="bold", zorder=5)
    top5 = sorted(links, key=lambda x: -x["count"])[:5]
    txt = "Top5 共现（次数 / lift）\n" + "\n".join(
        f'{l["source"]}-{l["target"]}   {l["count"]} / {l["lift"]:.1f}' for l in top5)
    ax.text(-1.40, -1.28, txt, fontsize=9, ha="left", va="bottom", color="#5a4a32",
            bbox=dict(boxstyle="round,pad=0.42", fc="#fbf7ef", ec="#d8c9ac", lw=0.9), zorder=6)
    ax.set_title("POI 共现网络（节点大小 = 提及量，边宽 = 共现次数）", fontsize=12.5, pad=16)
    save(fig, "fig17_cooccur")


def main():
    for fn in [fig01, fig02, fig03, fig04, fig05, fig06, fig07, fig08, fig09, fig10, fig11, fig12, fig13, fig14, fig15, fig16, fig17]:
        fn()
    print("done ->", FIG)


if __name__ == "__main__":
    main()
