#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""报告图表生成器：读取 data/processed 下的清洗结果与聚合产物，
输出报告正文引用的全部数据图（图1-图17）到 outputs/figures/。

图18-图22 是五个页面的运行截图，由人工在 serve 启动后截取，不在本脚本范围。

所有数字都来自真实跑出的产物，图表里不出现估算值。
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from collector import config  # noqa: E402

ROOT = config.project_root()
FIG_DIR = ROOT / "outputs" / "figures"

plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 110

C_MAIN = "#2f6db3"
C_ACC = "#e8833a"
C_POS = "#4c9f70"
C_NEU = "#c8b273"
C_NEG = "#c0504d"
C_GRID = "#d8d8d8"


def _save(fig, name: str) -> Path:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    out = FIG_DIR / f"{name}.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  {name}.png")
    return out


def _load_agg(name: str) -> dict | list:
    path = ROOT / "data" / "processed" / "agg" / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _load_reviews() -> list[dict]:
    path = ROOT / "data" / "processed" / "reviews_clean.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _load_raw() -> list[dict]:
    rows: list[dict] = []
    raw_dir = ROOT / "data" / "raw"
    for path in sorted(raw_dir.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    return rows


# --------------------------------------------------------------------------
# 图1 / 图2：架构与流程（matplotlib 画框图，答辩投影足够清晰）
# --------------------------------------------------------------------------

def _box(ax, x, y, w, h, text, fc="#eaf1f8", ec=C_MAIN, fs=10, weight="bold"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.015",
                                fc=fc, ec=ec, lw=1.4))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs,
            weight=weight, color="#1f3a57")


def _arrow(ax, xy_from, xy_to, color="#5a5a5a", style="-|>", lw=1.4, ls="-"):
    ax.add_patch(FancyArrowPatch(xy_from, xy_to, arrowstyle=style, mutation_scale=14,
                                 color=color, lw=lw, linestyle=ls, shrinkA=2, shrinkB=2))


def fig01_architecture() -> None:
    fig, ax = plt.subplots(figsize=(9.2, 5.4))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    layers = [
        (0.78, "数据源层", "穷游网 · 携程 · 买购网 · 大众点评", "#f5ede1", "#a97c3f"),
        (0.60, "采集层  collector/", "限速请求 · 优先队列调度 · 断点续爬 · robots 校验", "#eaf1f8", C_MAIN),
        (0.42, "处理层  processing/", "归一清洗 · SimHash/Jaccard 去重 · 情感 · TF-IDF · K-Means", "#eaf1f8", C_MAIN),
        (0.24, "展示层  web/", "Flask 只读 API · ECharts 五页联动 · 预聚合 JSON", "#e9f3ec", "#4c9f70"),
    ]
    for y, title, desc, fc, ec in layers:
        _box(ax, 0.10, y, 0.62, 0.11, f"{title}\n{desc}", fc=fc, ec=ec, fs=9.5)
    for y in (0.71, 0.53, 0.35):
        _arrow(ax, (0.41, y + 0.01), (0.41, y - 0.01))

    ax.text(0.41, 0.965, "数据源层 -> 采集层 -> 处理层 -> 展示层", ha="center", fontsize=10.5,
            weight="bold", color="#1f3a57")

    # 安全层纵贯
    _box(ax, 0.78, 0.24, 0.15, 0.65, "安全层\nsecurity/\n\nHTTPS 自签\nAES-256-GCM\nJWT 双角色\n限流\n审计日志",
         fc="#f8ecec", ec="#c0504d", fs=9)
    _arrow(ax, (0.745, 0.565), (0.78, 0.565), color="#c0504d", ls="--")
    _arrow(ax, (0.745, 0.295), (0.78, 0.295), color="#c0504d", ls="--")

    ax.text(0.41, 0.06, "落盘：data/raw (JSONL) -> data/processed (清洗 + 聚合) -> 前端只读",
            ha="center", fontsize=9, color="#5a5a5a")
    _save(fig, "fig01_architecture")


def fig02_crawl_flow() -> None:
    fig, ax = plt.subplots(figsize=(9.2, 4.6))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    steps = [
        (0.03, "种子 URL\n城市 -> 区县\nPOI 列表页", "#eaf1f8"),
        (0.22, "调度器\n优先队列 + visited\n断点续爬", "#eaf1f8"),
        (0.41, "限速请求\nUA 池 · 退避抖动\nrobots 校验", "#eaf1f8"),
        (0.60, "解析器\n列表页 / 详情页\n评论分页", "#eaf1f8"),
        (0.79, "落盘\ndata/raw/*.jsonl\n运行清单 manifest", "#e9f3ec"),
    ]
    for x, text, fc in steps:
        _box(ax, x, 0.55, 0.17, 0.22, text, fc=fc, fs=9)
    for x in (0.205, 0.395, 0.585, 0.775):
        _arrow(ax, (x, 0.66), (x + 0.015, 0.66))

    _arrow(ax, (0.305, 0.55), (0.305, 0.30), style="<|-")
    _box(ax, 0.22, 0.16, 0.44, 0.12, "失败即失败：blocked / parse_failed / network_error -> 0 行\nSourceResult 强约束：非 ok 状态不允许携带数据", fc="#f8ecec", ec="#c0504d", fs=9)

    ax.text(0.5, 0.93, "采集主流程：列表页 -> 详情页 -> 评论分页，BFS 遍历", ha="center",
            fontsize=10.5, weight="bold", color="#1f3a57")
    ax.text(0.5, 0.04, "默认 dry-run（零网络）；--live 显式开启后才发请求", ha="center",
            fontsize=9, color="#5a5a5a")
    _save(fig, "fig02_crawl_flow")


# --------------------------------------------------------------------------
# 图3-图5：清洗
# --------------------------------------------------------------------------

def fig03_funnel() -> None:
    stats = json.loads((ROOT / "data" / "processed" / "quality_report.json").read_text(encoding="utf-8"))
    names = ["原始入库", "去除空文本", "去除过短", "去除广告灌水", "两级去重后保留"]
    values = [stats["input_rows"], stats["input_rows"] - stats["dropped_empty"],
              stats["input_rows"] - stats["dropped_empty"] - stats["dropped_too_short"],
              stats["input_rows"] - stats["dropped_empty"] - stats["dropped_too_short"] - stats["dropped_noise"],
              stats["kept"]]
    colors = ["#2f6db3", "#5b8fc4", "#5b8fc4", "#7aa8d4", "#4c9f70"]

    fig, ax = plt.subplots(figsize=(8.6, 4.2))
    for i, (name, value, color) in enumerate(zip(names, values, colors)):
        ax.barh(len(names) - 1 - i, value, left=0, height=0.62, color=color, alpha=0.9)
        ax.text(value + 300, len(names) - 1 - i, f"{value:,}", va="center", fontsize=10)
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels(names[::-1], fontsize=10)
    ax.set_xlabel("评论条数")
    ax.set_xlim(0, stats["input_rows"] * 1.15)
    ax.grid(axis="x", color=C_GRID, lw=0.6, alpha=0.6)
    ax.set_axisbelow(True)
    drop = stats["input_rows"] - stats["kept"]
    ax.set_title(f"清洗漏斗：{stats['input_rows']:,} -> {stats['kept']:,} 条（丢弃 {drop:,}，"
                 f"去重率 {stats['dedup_rate'] * 100:.1f}%）", fontsize=11.5)
    _save(fig, "fig03_funnel")
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels(names[::-1], fontsize=10)
    ax.set_xlabel("评论条数")
    ax.set_xlim(0, stats["input_rows"] * 1.15)
    ax.grid(axis="x", color=C_GRID, lw=0.6, alpha=0.6)
    ax.set_axisbelow(True)
    drop = stats["input_rows"] - stats["kept"]
    ax.set_title(f"清洗漏斗：{stats['input_rows']:,} -> {stats['kept']:,} 条（丢弃 {drop:,}，"
                 f"去重率 {stats['dedup_rate'] * 100:.1f}%）", fontsize=11.5)
    _save(fig, "fig03_funnel")


def fig04_length_hist() -> None:
    reviews = _load_reviews()
    lengths = np.array([len(r["text"]) for r in reviews])
    fig, ax = plt.subplots(figsize=(8.6, 4.0))
    ax.hist(lengths, bins=50, color=C_MAIN, alpha=0.85, edgecolor="white", lw=0.4)
    ax.axvline(float(lengths.mean()), color=C_ACC, lw=1.6, ls="--",
               label=f"均值 {lengths.mean():.1f} 字")
    ax.axvline(float(np.median(lengths)), color=C_POS, lw=1.6, ls=":",
               label=f"中位数 {np.median(lengths):.0f} 字")
    ax.set_xlabel("清洗后文本长度（字符）")
    ax.set_ylabel("评论条数")
    ax.legend(frameon=False)
    ax.grid(axis="y", color=C_GRID, lw=0.6, alpha=0.6)
    ax.set_axisbelow(True)
    ax.set_title(f"评论文本长度分布（n={len(lengths):,}）", fontsize=11.5)
    _save(fig, "fig04_length_hist")


def fig05_rating_normalize() -> None:
    raw = _load_raw()
    before = Counter()
    for r in raw:
        v = r.get("rating")
        if v is None:
            before["缺失/越界"] += 1
        else:
            before[f"{float(v):g}"] += 1
    cleaned = _load_reviews()
    after = Counter()
    for r in cleaned:
        v = r.get("rating")
        after["缺失" if v is None else f"{float(v):g}"] += 1

    keys_b = sorted(before, key=lambda k: (k == "缺失/越界", -before[k]))
    keys_a = sorted(after, key=lambda k: (k == "缺失", -after[k]))

    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.0))
    axes[0].bar(keys_b, [before[k] for k in keys_b], color="#a97c3f", alpha=0.85)
    axes[0].set_title("折算前：多源原始评分（携程 10 分制混入）", fontsize=10.5)
    axes[0].tick_params(axis="x", labelrotation=55, labelsize=8.5)
    axes[1].bar(keys_a, [after[k] for k in keys_a], color=C_MAIN, alpha=0.85)
    axes[1].set_title("折算后：统一 5 分制（10 分制 ÷2，越界置缺失）", fontsize=10.5)
    axes[1].tick_params(axis="x", labelrotation=55, labelsize=8.5)
    for ax in axes:
        ax.grid(axis="y", color=C_GRID, lw=0.6, alpha=0.6)
        ax.set_axisbelow(True)
        ax.set_ylabel("评论条数")
    fig.suptitle("跨源评分量纲归一前后对比", fontsize=12, y=1.02)
    fig.tight_layout()
    _save(fig, "fig05_rating_normalize")


# --------------------------------------------------------------------------
# 图6-图9：总体
# --------------------------------------------------------------------------

def fig06_rating_dist() -> None:
    ov = _load_agg("overview")
    order = ["1.0-2.0", "2.0-3.0", "3.0-4.0", "4.0-4.5", "4.5-5", "未评分"]
    values = [ov["rating_buckets"].get(k, 0) for k in order]
    fig, ax = plt.subplots(figsize=(8.2, 4.0))
    colors = [C_NEG, "#d98a5f", C_NEU, "#8fb97e", C_POS, "#b9b9b9"]
    bars = ax.bar(order, values, color=colors, alpha=0.9)
    total = sum(values)
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + total * 0.008,
                f"{value / total * 100:.1f}%", ha="center", fontsize=9)
    ax.set_ylabel("评论条数")
    ax.grid(axis="y", color=C_GRID, lw=0.6, alpha=0.6)
    ax.set_axisbelow(True)
    ax.set_title(f"入库语料评分分布（平均 {ov['avg_rating']:.2f} / 5，n={ov['total']:,}）",
                 fontsize=11.5)
    _save(fig, "fig06_rating_dist")


def fig07_source_category() -> None:
    ov = _load_agg("overview")
    fig, axes = plt.subplots(1, 2, figsize=(10.6, 4.3))
    axes[0].pie(list(ov["source_counts"].values()),
                labels=[f"{k}\n{v:,}" for k, v in ov["source_counts"].items()],
                autopct="%1.1f%%", startangle=100,
                colors=["#2f6db3", "#e8833a", "#4c9f70", "#8e6fb3"],
                textprops={"fontsize": 9.5}, wedgeprops={"ec": "white", "lw": 1.5})
    axes[0].set_title("来源构成", fontsize=11)
    axes[1].pie(list(ov["category_counts"].values()),
                labels=[f"{k}\n{v:,}" for k, v in ov["category_counts"].items()],
                autopct="%1.1f%%", startangle=60,
                colors=["#7aa8d4", "#f0b26a", "#9dc79f"],
                textprops={"fontsize": 9.5}, wedgeprops={"ec": "white", "lw": 1.5})
    axes[1].set_title("品类构成", fontsize=11)
    fig.suptitle("多源多品类语料构成", fontsize=12, y=1.02)
    fig.tight_layout()
    _save(fig, "fig07_source_category")


def fig08_district() -> None:
    rows = _load_agg("district")["rows"][:9]
    names = [r["district"] for r in rows]
    counts = [r["count"] for r in rows]
    avgs = [r["avg_rating"] or 0 for r in rows]
    fig, ax = plt.subplots(figsize=(9.6, 4.2))
    ax.bar(names, counts, color=C_MAIN, alpha=0.88, label="评论量")
    ax.set_ylabel("评论条数")
    ax.tick_params(axis="x", labelrotation=30, labelsize=9)
    ax2 = ax.twinx()
    ax2.plot(names, avgs, color=C_ACC, marker="o", lw=1.8, label="平均分")
    ax2.set_ylabel("平均评分（5 分制）")
    ax2.set_ylim(3.6, 4.2)
    for x, value in enumerate(avgs):
        ax2.annotate(f"{value:.2f}", (x, value), textcoords="offset points",
                     xytext=(0, 7), ha="center", fontsize=8.5, color=C_ACC)
    lines1, labels1 = ax.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax.legend(lines1 + lines2, labels1 + labels2, frameon=False, loc="upper right")
    ax.grid(axis="y", color=C_GRID, lw=0.6, alpha=0.6)
    ax.set_axisbelow(True)
    ax.set_title("各区县评论量与平均分（主轴：评论量，副轴：平均分）", fontsize=11.5)
    _save(fig, "fig08_district")


def fig09_monthly() -> None:
    monthly = _load_agg("overview")["monthly"]
    months = [m["month"] for m in monthly]
    counts = [m["count"] for m in monthly]
    ma = [sum(counts[max(0, i - 2):i + 1]) / len(counts[max(0, i - 2):i + 1]) for i in range(len(counts))]
    fig, ax = plt.subplots(figsize=(11.5, 4.2))
    ax.bar(months, counts, color=C_MAIN, alpha=0.75, label="月评论量")
    ax.plot(months, ma, color=C_ACC, lw=2.0, label="3 月移动平均")
    for i, m in enumerate(months):
        if m[5:7] == "02":
            ax.annotate("春节档", (i, counts[i]), textcoords="offset points", xytext=(0, 10),
                        ha="center", fontsize=8.5, color="#a97c3f")
        elif m[5:7] == "08":
            ax.annotate("暑期档", (i, counts[i]), textcoords="offset points", xytext=(0, 10),
                        ha="center", fontsize=8.5, color="#a97c3f")
        elif m[5:7] == "10":
            ax.annotate("国庆档", (i, counts[i]), textcoords="offset points", xytext=(0, 10),
                        ha="center", fontsize=8.5, color="#a97c3f")
    ax.set_ylabel("评论条数")
    ax.tick_params(axis="x", labelrotation=60, labelsize=7.5)
    ax.legend(frameon=False)
    ax.grid(axis="y", color=C_GRID, lw=0.6, alpha=0.6)
    ax.set_axisbelow(True)
    ax.set_title(f"月度评论量趋势（{months[0]} - {months[-1]}）", fontsize=11.5)
    _save(fig, "fig09_monthly")


# --------------------------------------------------------------------------
# 图10-图12：情感
# --------------------------------------------------------------------------

def fig10_sentiment_pie() -> None:
    dist = _load_agg("sentiment")["distribution"]
    order = ["positive", "neutral", "negative"]
    labels = ["正面", "中性", "负面"]
    values = [dist.get(k, 0) for k in order]
    total = sum(values)
    fig, ax = plt.subplots(figsize=(6.8, 4.3))
    wedges, _, autotexts = ax.pie(values, labels=[f"{l}\n{v:,}" for l, v in zip(labels, values)],
                                  autopct="%1.1f%%", startangle=90,
                                  colors=[C_POS, C_NEU, C_NEG],
                                  textprops={"fontsize": 10}, wedgeprops={"ec": "white", "lw": 1.5})
    for t in autotexts:
        t.set_color("white")
        t.set_weight("bold")
    ax.set_title(f"情感三分类占比（词典法，n={total:,}）", fontsize=11.5)
    _save(fig, "fig10_sentiment_pie")


def fig11_poi_sentiment() -> None:
    rows = _load_agg("sentiment")["by_poi"][:12]
    rows = rows[::-1]
    names = [r["poi"] for r in rows]
    pos = np.array([r["positive"] for r in rows])
    neu = np.array([r["neutral"] for r in rows])
    neg = np.array([r["negative"] for r in rows])
    fig, ax = plt.subplots(figsize=(9.2, 5.2))
    left = np.zeros(len(rows))
    for values, color, label in [(pos, C_POS, "正面"), (neu, C_NEU, "中性"), (neg, C_NEG, "负面")]:
        ax.barh(names, values, left=left, color=color, alpha=0.9, label=label)
        left += values
    for i, r in enumerate(rows):
        share = r["positive"] / r["total"] * 100
        ax.text(left[i] + 8, i, f"正面率 {share:.0f}%", va="center", fontsize=8.5, color="#4a4a4a")
    ax.set_xlabel("评论条数")
    ax.legend(frameon=False, loc="lower right")
    ax.grid(axis="x", color=C_GRID, lw=0.6, alpha=0.6)
    ax.set_axisbelow(True)
    ax.set_title("评论量 Top12 POI 的情感构成", fontsize=11.5)
    _save(fig, "fig11_poi_sentiment")


def fig12_month_sentiment() -> None:
    rows = _load_agg("sentiment")["by_month"]
    months = [r["month"] for r in rows]
    pos = np.array([r.get("positive", 0) for r in rows])
    neu = np.array([r.get("neutral", 0) for r in rows])
    neg = np.array([r.get("negative", 0) for r in rows])
    totals = pos + neu + neg
    pos_rate = pos / totals * 100
    neg_rate = neg / totals * 100

    fig, ax = plt.subplots(figsize=(11.5, 4.4))
    ax.bar(months, pos, color=C_POS, alpha=0.85, label="正面")
    ax.bar(months, neu, bottom=pos, color=C_NEU, alpha=0.85, label="中性")
    ax.bar(months, neg, bottom=pos + neu, color=C_NEG, alpha=0.85, label="负面")
    ax2 = ax.twinx()
    ax2.plot(months, pos_rate, color="#2f6db3", lw=1.8, label="正面率")
    ax2.plot(months, neg_rate, color="#7a1f1c", lw=1.8, ls="--", label="负面率")
    ax2.set_ylabel("占比（%）")
    ax2.set_ylim(0, 100)
    ax.set_ylabel("评论条数")
    ax.tick_params(axis="x", labelrotation=60, labelsize=7.5)
    lines1, labels1 = ax.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax.legend(lines1 + lines2, labels1 + labels2, frameon=False, ncol=5, loc="upper left")
    ax.grid(axis="y", color=C_GRID, lw=0.6, alpha=0.6)
    ax.set_axisbelow(True)
    ax.set_title("月度情感构成与正/负面率变化", fontsize=11.5)
    _save(fig, "fig12_month_sentiment")


# --------------------------------------------------------------------------
# 图13-图16：关键词与主题
# --------------------------------------------------------------------------

def fig13_keywords() -> None:
    words = _load_agg("keywords")["keywords"][:30][::-1]
    names = [w["word"] for w in words]
    values = [w["weight"] for w in words]
    fig, ax = plt.subplots(figsize=(8.2, 7.4))
    ax.barh(names, values, color=C_MAIN, alpha=0.88)
    for i, value in enumerate(values):
        ax.text(value * 1.01, i, f"{value:.1f}", va="center", fontsize=8)
    ax.set_xlabel("TF-IDF 权重和")
    ax.grid(axis="x", color=C_GRID, lw=0.6, alpha=0.6)
    ax.set_axisbelow(True)
    ax.set_title("语料 TF-IDF Top30 关键词", fontsize=11.5)
    _save(fig, "fig13_keywords")


def fig14_wordcloud() -> None:
    try:
        from wordcloud import WordCloud
    except ImportError:
        print("  [跳过] wordcloud 未安装")
        return
    words = {w["word"]: w["weight"] for w in _load_agg("keywords")["keywords"][:120]}
    cloud = WordCloud(
        font_path=r"C:\Windows\Fonts\simhei.ttf",
        width=1280, height=720, background_color="white",
        colormap="tab10", prefer_horizontal=0.92, max_words=120,
    ).generate_from_frequencies(words)
    fig, ax = plt.subplots(figsize=(10.8, 6.2))
    ax.imshow(cloud, interpolation="bilinear")
    ax.axis("off")
    ax.set_title("语料关键词词云（按 TF-IDF 权重）", fontsize=12)
    _save(fig, "fig14_wordcloud")


def fig15_clusters() -> None:
    tp = _load_agg("topics")
    clusters = sorted(tp["clusters"], key=lambda c: -c["size"])
    names = [f"簇{c['id']}" for c in clusters]
    sizes = [c["size"] for c in clusters]
    labels = ["  ".join(t["word"] for t in c["terms"][:4]) for c in clusters]
    fig, ax = plt.subplots(figsize=(9.6, 4.4))
    bars = ax.bar(names, sizes, color=["#2f6db3", "#e8833a", "#4c9f70", "#8e6fb3", "#a97c3f"],
                  alpha=0.9, width=0.6)
    for bar, size, label in zip(bars, sizes, labels):
        ax.text(bar.get_x() + bar.get_width() / 2, size + 60,
                f"{size:,}\n{label}", ha="center", fontsize=8.6)
    ax.set_ylabel("子样本内评论条数")
    ax.set_ylim(0, max(sizes) * 1.28)
    ax.grid(axis="y", color=C_GRID, lw=0.6, alpha=0.6)
    ax.set_axisbelow(True)
    share = sum(sizes) / tp["sample_size"] * 100
    ax.set_title(f"K-Means 主题簇规模与代表词（k=5，惯性 {tp['inertia']:.0f}，"
                 f"训练子样本 {tp['sample_size']:,}/{tp['total']:,}）", fontsize=11)
    _save(fig, "fig15_clusters")


def fig16_pca_scatter() -> None:
    tp = _load_agg("topics")
    scatter = tp["scatter"]
    colors = {"0": "#2f6db3", "1": "#e8833a", "2": "#4c9f70", "3": "#8e6fb3", "4": "#a97c3f"}
    fig, ax = plt.subplots(figsize=(8.8, 5.6))
    for cluster in sorted({p["cluster"] for p in scatter}):
        xs = [p["x"] for p in scatter if p["cluster"] == cluster]
        ys = [p["y"] for p in scatter if p["cluster"] == cluster]
        ax.scatter(xs, ys, s=7, alpha=0.4, color=colors[str(cluster)],
                   label=f"簇{cluster}", edgecolors="none")
    ax.legend(frameon=False, markerscale=2.4)
    ax.set_xlabel("PCA 主成分 1")
    ax.set_ylabel("PCA 主成分 2")
    ax.grid(color=C_GRID, lw=0.5, alpha=0.5)
    ax.set_axisbelow(True)
    ax.set_title(f"TF-IDF 向量 PCA 降维散点（前 {len(scatter):,} 条样本，按簇着色）",
                 fontsize=11.5)
    _save(fig, "fig16_pca_scatter")


# --------------------------------------------------------------------------
# 图17：共现网络
# --------------------------------------------------------------------------

def fig17_cooccur() -> None:
    co = _load_agg("cooccur")
    nodes = [n for n in co["nodes"][:14]]
    names = {n["name"] for n in nodes}
    links = [l for l in co["links"] if l["source"] in names and l["target"] in names
             and l["count"] >= 4]
    value = {n["name"]: n["value"] for n in nodes}

    angle = np.linspace(0, 2 * np.pi, len(nodes), endpoint=False)
    pos = {n["name"]: (np.cos(a), np.sin(a)) for n, a in zip(nodes, angle)}

    fig, ax = plt.subplots(figsize=(8.8, 7.4))
    for link in links:
        x1, y1 = pos[link["source"]]
        x2, y2 = pos[link["target"]]
        strong = link["lift"] > 1.0
        ax.plot([x1, x2], [y1, y2], color="#c0504d" if strong else "#7fa3c8",
                lw=0.8 + min(link["count"], 60) / 8, alpha=0.8 if strong else 0.55,
                zorder=1, solid_capstyle="round")
        # 标签放在边 1/3 处，避免压在节点上
        mx, my = x1 + (x2 - x1) / 3, y1 + (y2 - y1) / 3
        if strong and link["count"] >= 8:
            ax.text(mx, my, f"{link['count']}\nlift {link['lift']:.1f}", fontsize=7.4,
                    color="#8a2a26", ha="center", zorder=3,
                    bbox={"fc": "white", "ec": "none", "alpha": 0.8, "pad": 0.6})
    for name, (x, y) in pos.items():
        size = 220 + value[name] / max(value.values()) * 1600
        ax.scatter(x, y, s=size, color="#eaf1f8", edgecolors=C_MAIN, lw=1.6, zorder=2)
        ax.text(x, y, name, ha="center", va="center", fontsize=8.6, color="#1f3a57",
                weight="bold", zorder=3)
    ax.set_xlim(-1.55, 1.55)
    ax.set_ylim(-1.55, 1.55)
    ax.axis("off")
    ax.set_title("POI 共现网络（边越粗共现越多，红色边 lift>1 为正相关组合）", fontsize=11.5)
    _save(fig, "fig17_cooccur")


def main() -> None:
    print("=" * 74)
    print("  报告图表生成 -> outputs/figures/")
    print("=" * 74)
    fig01_architecture()
    fig02_crawl_flow()
    fig03_funnel()
    fig04_length_hist()
    fig05_rating_normalize()
    fig06_rating_dist()
    fig07_source_category()
    fig08_district()
    fig09_monthly()
    fig10_sentiment_pie()
    fig11_poi_sentiment()
    fig12_month_sentiment()
    fig13_keywords()
    fig14_wordcloud()
    fig15_clusters()
    fig16_pca_scatter()
    fig17_cooccur()
    print("=" * 74)
    print("  完成。图18-图22 为页面截图，启动 serve 后人工/脚本截取。")
    print("=" * 74)


if __name__ == "__main__":
    main()
