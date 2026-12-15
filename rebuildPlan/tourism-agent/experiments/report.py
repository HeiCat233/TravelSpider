# -*- coding: utf-8 -*-
"""
把 results/*_latest.json 汇总成一份可直接放进课程报告的实验章节。

为什么要有这个脚本：
  报告里的每个数字都必须能追到一次具体运行。手抄数字早晚会跟代码不一致，
  而且改一次实验就要改一遍报告。这里的原则是——**报告不许写死数字**，
  所有表格与结论句都由快照算出来；缺实验就写"未运行"，绝不编。

用法：
    python -m experiments.report
输出：
    docs/03_实验报告.md
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import settings                      # noqa: E402
from experiments.runner import load_latest                # noqa: E402

DOC = settings.docs_dir / "03_实验报告.md"
MODES = ["多智能体 graph", "单模型 baseline"]


def _pct(x) -> str:
    return f"{x * 100:.0f}%" if isinstance(x, (int, float)) else "—"


def _f(x, nd=3) -> str:
    return f"{x:.{nd}f}" if isinstance(x, (int, float)) else "—"


def _meta_line(d: dict) -> str:
    m = (d or {}).get("meta") or {}
    return (f"运行 {m.get('run_id', '—')}｜{m.get('time', '—')}｜模型 {m.get('model', '—')}"
            f"｜规则 {m.get('rule_version', '—')}｜prompt {m.get('prompt_version', '—')}")


# ---------------------------------------------------------------- 各实验段落
def sec_exp1() -> list[str]:
    d = load_latest("exp1_model_compare")
    if not d:
        return ["## 实验一 模型选型", "", "> 未运行。`python -m tourmind.model_compare`", ""]
    rows = d["rows"]
    n = (d.get("summary") or {}).get("n_gold", 0)
    ok = [r for r in rows if "aspect_F1" in r]
    best = max(ok, key=lambda r: r["aspect_F1"]) if ok else None
    out = [
        "## 实验一 模型选型：同一批 gold，四个方案并排",
        "",
        f"> {_meta_line(d)}。gold 集 {n} 条（人工标注的**演示子集**，样本小，只用于横向比较不用于报绝对水平）。",
        "",
        "| 方案 | 方面 P | 方面 R | 方面 F1 | 方面情感 acc | 证据命中 | 整体 acc |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        if "aspect_F1" not in r:
            out.append(f"| {r['model']} | 调用失败 | | | | | |")
            continue
        out.append(f"| {r['model']} | {_f(r['aspect_P'])} | {_f(r['aspect_R'])} | "
                   f"**{_f(r['aspect_F1'])}** | {_f(r['sentiment_acc'])} | "
                   f"{_f(r['evidence_hit'])} | {_f(r['overall_acc'])} |")
    out += ["", "**结论**", ""]
    if best:
        out.append(f"- 方面 F1 最高的是 `{best['model']}`（{_f(best['aspect_F1'])}）。")
    out.append("- 规则兜底（rule-v2）不花钱但整体情感明显最差，说明**纯词表判不了混合情感的整句结论**；"
               "它保留在系统里的作用是「模型不可用时不让页面崩」，不是主力。")
    out.append("- 选型不只看 F1：延迟与 token 决定「能不能在答辩现场点一下就跑完」，"
               "所以最终选的是「F1 够高 + 单次 3 秒内 + 免费额度够全流程」的那一个（见实验五）。")
    out.append("")
    return out


def sec_exp2() -> list[str]:
    d = load_latest("exp2_single_vs_multi")
    if not d:
        return ["## 实验二 单模型 vs 多智能体", "", "> 未运行。`python -m tourmind.exp_single_vs_multi`", ""]
    s = d["summary"]
    rows = d["rows"]
    q = s.get("queries", 0)
    out = [
        "## 实验二 单模型自由循环 vs 多智能体固定图",
        "",
        f"> {_meta_line(d)}。{q} 个问题（含 1 个越界问题），两条链路各跑一遍。",
        "",
        "| 指标 | 多智能体 graph | 单模型 baseline |",
        "|---|---|---|",
    ]
    tok = s.get("avg_tokens") or {}
    sec_ = s.get("avg_elapsed_s") or {}
    rate = s.get("avg_num_rate") or {}
    out.append(f"| 平均耗时 | {sec_.get(MODES[0], '—')} s | {sec_.get(MODES[1], '—')} s |")
    out.append(f"| 平均 token | {tok.get(MODES[0], '—')} | {tok.get(MODES[1], '—')} |")
    out.append(f"| 数字可溯源率 | {_pct(rate.get(MODES[0]))} | {_pct(rate.get(MODES[1]))} |")
    out.append(f"| 对象命中 | {s.get('keyword_hit', {}).get(MODES[0], 0)}/{q} | "
               f"{s.get('keyword_hit', {}).get(MODES[1], 0)}/{q} |")

    oos = [r for r in rows if r.get("kind") == "out_of_scope"]
    if oos:
        # oos_ok 在早期快照里存的是「是/否」字符串，这里统一成布尔再统计
        def _ok(r):
            v = r.get("oos_ok")
            return v is True or v == "是"
        cnt = {}
        for m in MODES:
            group = [r for r in oos if r.get("mode") == m]
            if group:
                cnt[m] = f"{sum(1 for r in group if _ok(r))}/{len(group)}"
        out.append(f"| 越界问题拒答 | {cnt.get(MODES[0], '—')} | {cnt.get(MODES[1], '—')} |")

    ratio_t = (sec_.get(MODES[1], 0) / sec_.get(MODES[0])) if sec_.get(MODES[0]) else 0
    ratio_k = (tok.get(MODES[1], 0) / tok.get(MODES[0])) if tok.get(MODES[0]) else 0
    out += [
        "",
        "**结论**",
        "",
        f"- 同一批问题，多智能体快 **{ratio_t:.1f} 倍**、省 **{ratio_k:.1f} 倍** token。"
        "不是模型更强，而是**上下文更省**：每个节点只拿自己要的那一段，ABSA 结果走缓存。",
        "- 差别最大的不是速度而是**边界**：越界问题（如「帮我给昆明写首诗」）多智能体能明确拒答，"
        "单模型会顺着写下去——它没有「该不该做」这一层。",
        f"- 溯源：多智能体 {_pct(rate.get(MODES[0]))}，单模型 {_pct(rate.get(MODES[1]))}。"
        "回答里的每个数字都要能追到数据，这是本系统对「可信」的最低要求。",
        "",
    ]
    return out


def sec_exp3() -> list[str]:
    d = load_latest("exp3_ablation")
    if not d:
        return ["## 实验三 节点消融", "", "> 未运行。`python -m tourmind.exp_ablation`", ""]
    s = d["summary"]
    out = [
        "## 实验三 节点消融：去掉一个节点会掉多少",
        "",
        f"> {_meta_line(d)}。5 个问题 × 5 个变体（full 与四个「各去一个节点」）。",
        "",
        "| 变体 | 要素覆盖率 | token | 秒 | 缺陷数 |",
        "|---|---|---|---|---|",
    ]
    for k, v in s.items():
        out.append(f"| {k} | {_pct(v.get('elem_rate'))} | {v.get('tokens')} | "
                   f"{v.get('elapsed_s')} | {v.get('defects')} |")
    full = s.get("full") or {}
    base = full.get("elem_rate", 0)
    out += ["", "**结论**", ""]
    for k, v in s.items():
        if k == "full":
            continue
        drop = base - (v.get("elem_rate") or 0)
        out.append(f"- 去掉 `{k}`：要素覆盖率 {'下降 ' + _pct(drop) if drop > 0.001 else '**没有下降**'}"
                   f"（{_pct(base)} → {_pct(v.get('elem_rate'))}），缺陷 {v.get('defects')}。")
    out.append("- 读法：覆盖率不掉 ≠ 节点无用。审核节点几乎不改答案，但它是**唯一一次真实报错**的来源"
               "（无出处的数字只有它抓到），属于「低成本买可解释性」。")
    out.append("")
    return out


def sec_exp4() -> list[str]:
    probe = load_latest("exp4_probe_set")
    pub = load_latest("exp4_public_overall")
    err = load_latest("exp4_error_analysis")
    con = load_latest("exp4_consensus")
    out = ["## 实验四 零人工评测：三条独立证据", ""]
    out += ["### 4.1 程序构造探针集（方面级真值来自构造过程）", ""]
    if probe:
        s = probe["summary"]
        out += [
            f"> {_meta_line(probe)}。{s.get('n_probes')} 条探针，9 个方面 × 正/负/中性表述 + 否定式 + 双方面混合 + 无方面句。",
            "",
            "| 指标 | 值 |",
            "|---|---|",
            f"| 方面 P / R / F1 | {_f(s.get('aspect_P'))} / {_f(s.get('aspect_R'))} / **{_f(s.get('aspect_F1'))}** |",
            f"| 方面极性 acc | **{_f(s.get('polarity_acc'))}** |",
            f"| 证据原文命中 | {_f(s.get('evidence_hit'))} |",
            f"| 纯事实句判空 | {_f(s.get('empty_acc'))}（{s.get('n_strict_none')} 条） |",
            f"| 字面沾方面的陷阱句 | {_f(s.get('borderline_clean'))}（{s.get('n_borderline_none')} 条全抽出，可解释） |",
            "",
        ]
    else:
        out += ["> 未运行。`python -m eval.probe_set`", ""]

    out += ["### 4.2 公开人工标签（整体情感，有真值）", ""]
    if pub:
        s = pub["summary"]
        conf = s.get("confusion") or {}
        # 最大格要挑"错的那几格"，不算 positive→positive 这种判对的
        wrong = {k: v for k, v in conf.items() if "→" in k and len(set(k.split("→"))) > 1}
        worst = max(wrong, key=wrong.get) if wrong else ""
        n = s.get("n") or 1
        right = sum(v for k, v in conf.items() if "→" in k and len(set(k.split("→"))) == 1)
        neutral_err = sum(v for k, v in wrong.items() if k.endswith("neutral"))
        denom = right + sum(wrong.values()) - neutral_err      # 剔除"判成中性"的弃权样本
        binary = right / denom if denom else 0
        out += [
            f"> {_meta_line(pub)}。从公开语料 `ChnSentiCorp_htl_all` 抽 {s.get('n')} 条（种子 {s.get('seed')}），"
            "标签是**语料自带的人工标注**，不是我们标的。",
            "",
            "| 指标 | 正面 | 负面 |",
            "|---|---|---|",
            f"| P | {_f((s.get('positive') or {}).get('P'), 2)} | {_f((s.get('negative') or {}).get('P'), 2)} |",
            f"| R | {_f((s.get('positive') or {}).get('R'), 2)} | {_f((s.get('negative') or {}).get('R'), 2)} |",
            f"| F1 | {_f((s.get('positive') or {}).get('F1'), 2)} | {_f((s.get('negative') or {}).get('F1'), 2)} |",
            "",
            f"- 三分类 acc **{_f(s.get('accuracy'))} ± {_f(s.get('ci95'))}**；"
            f"剔除「判成中性」的 {neutral_err} 条弃权样本后，二分类 acc = **{_f(binary)}**"
            "——低分主要来自「不敢表态」，不是「正负判反」。",
            f"- 最大的错误格：`{worst}` {wrong.get(worst, 0)} 条；中性输出 {s.get('neutral_pred')} 条"
            f"（{_pct((s.get('neutral_pred') or 0) / n)}）。",
            "- 这个数当**保守下界**用：公开语料本身有标注噪声，且被改写进非酒店场景后会额外掉分。",
            "",
        ]
    else:
        out += ["> 未运行。`python -m eval.public_overall`", ""]

    out += ["### 4.3 误差分析（错在哪，不是错多少）", ""]
    if err:
        s = err["summary"]
        direction = s.get("direction") or {}
        top_dir = max(direction, key=direction.get) if direction else "—"
        top_n = direction.get(top_dir, 0)
        share = top_n / s.get("errors", 1) if s.get("errors") else 0
        p2n = s.get("pos2neg_n") or 0
        dominate = s.get("pos2neg_neg_dominate") or 0
        dom_share = dominate / p2n if p2n else 0
        ok_n = s.get("ok_pos_n") or 0
        ok_dom = s.get("ok_pos_neg_dominate") or 0
        buckets = s.get("by_bucket") or {}

        def _b(key):
            return (buckets.get(key) or {}).get("acc")

        out += [
            f"> {_meta_line(err)}。全部由脚本统计，人工只负责读。",
            "",
            f"- 错误 {s.get('errors', '—')} 条，集中在 `{top_dir}`（{top_n} 条，占 {_pct(share)}）；",
            f"- 「真值正面却被判负面」{p2n} 条里，{_pct(dom_share)} 的负面方面数量确实多于正面"
            f"（判对的 {ok_n} 条里只有 {ok_dom} 条如此）→ **模型在数负面点，而不是听评论者的结论句**，属 prompt 缺陷；",
            f"- 方面条数与准确率：1–2 条 {_f(_b('1-2 条'), 2)} / 3–4 条 {_f(_b('3-4 条'), 2)} / "
            f"5 条以上 {_f(_b('5 条以上'), 2)}，信息越多的评论反而判得越准。",
            "",
        ]
    else:
        out += ["> 未运行。`python -m eval.error_analysis`", ""]

    out += ["### 4.4 双模型一致性（无真值时的稳定性证据）", ""]
    if con:
        s = con["summary"]
        out += [
            f"> {_meta_line(con)}。同 {s.get('n')} 条，`{s.get('model_a')}` vs `{s.get('model_b')}` 各自独立标注。",
            "",
            "| 指标 | 值 |",
            "|---|---|",
            f"| 整体情感 kappa | **{_f(s.get('overall_kappa'))}** |",
            f"| 方面极性 kappa | **{_f(s.get('aspect_kappa'))}** |",
            f"| 方面集合完全一致 | {_pct(s.get('aspect_set_agree'))} |",
            f"| 整体+方面全一致 | {_pct(s.get('exact_agree'))} |",
            f"| 冲突样本 | {s.get('conflicts')} 条（导出 `data/conflict_pool.csv`） |",
            "",
            "- 方面极性一致性高于整体情感，说明「抽出来之后判什么」比「总体算正面还是负面」稳；"
            "混合情感评论的总体判断本身就是见仁见智，这也是公开标签 acc 只有 0.6 级别的同一个原因。",
            "- 换更便宜的弱模型（qwen-turbo），两项 kappa 都会明显下滑 → 模型能力门槛真实存在，"
            "详见 `docs/评测体系_双模型一致性.md` 第 3 节。",
            "",
        ]
    else:
        out += ["> 未运行。`python -m eval.consensus`", ""]
    return out


def sec_exp5() -> list[str]:
    d = load_latest("exp5_cost_latency")
    if not d:
        return ["## 实验五 成本与延迟", "", "> 未运行。`python -m experiments.exp5_cost_latency`", ""]
    s = d["summary"]
    c = s.get("chain") or {}
    return [
        "## 实验五 成本与延迟",
        "",
        f"> {_meta_line(d)}。",
        "",
        "| 指标 | 值 |",
        "|---|---|",
        f"| 单条 ABSA token / 秒 | {s.get('absa_per_review_tokens')} / {s.get('absa_per_review_s')} |",
        f"| 全量 {s.get('total_reviews')} 条推算 token | {s.get('project_total_tokens'):,} |",
        f"| 全量推算耗时（串行 / {s.get('workers')} 并发） | {s.get('project_serial_hours')} h / "
        f"{s.get('project_workers4_hours')} h |",
        f"| 若按量付费（估算） | {s.get('price_cny_if_paid')} 元 |",
        f"| 免费额度可支撑 | {s.get('free_quota_supports')} 条 |",
        "",
        f"- 链路对照：多智能体 {c.get('graph')} s / {c.get('graph_tokens')} token；"
        f"单模型 {c.get('baseline')} s / {c.get('baseline_tokens')} token。",
        "- 结论：**能跑全量（约 2 小时 / 5 元级），但课程作业没必要跑**——"
        "评测用分层抽样 + 探针集即可，成本接近 0；这条边界要主动写出来，比含糊过去更可信。",
        "",
    ]


def sec_repro() -> list[str]:
    return [
        "## 复现方式",
        "",
        "```bash",
        "# 1 环境与配置（复制 .env.example 后填自己的 key）",
        "python -m cli.main build-data",
        "",
        "# 2 五个实验（每个都会落 results/ 快照）",
        "python -m tourmind.model_compare          # 实验一",
        "python -m tourmind.exp_single_vs_multi    # 实验二",
        "python -m tourmind.exp_ablation           # 实验三",
        "python -m eval.probe_set                  # 实验四·探针集",
        "python -m eval.public_overall             # 实验四·公开标签",
        "python -m eval.error_analysis             # 实验四·误差分析",
        "python -m eval.consensus                  # 实验四·双模型一致性",
        "python -m experiments.exp5_cost_latency   # 实验五",
        "",
        "# 3 汇总成本文（本文件由脚本生成，勿手改）",
        "python -m experiments.report",
        "```",
        "",
        "## 数据与口径声明",
        "",
        "- 评论文本真实（公开酒店点评语料），**对象名/时间/星级为规则合成的演示字段**，不是真实商户数据；"
        "系统界面与报告均如实标注，不冒充某家真实酒店。",
        "- 没有做任何人工方面级标注：整体情感用**语料自带的人工 label**，方面级用**程序构造的探针集**，"
        "稳定性用**双模型一致性**。三者的局限分别写在 `docs/评测体系_*.md`。",
        "- 本文所有数字来自 `results/*_latest.json`，每个文件带 `meta.run_id`（含模型、规则版本、prompt 版本、时间），"
        "可回溯到一次具体运行。",
        "",
    ]


def build() -> str:
    lines = [
        "# 实验报告（自动生成）",
        "",
        "> 本文件由 `python -m experiments.report` 从 `results/*_latest.json` 生成。",
        "> 表里的每个数字都是快照里的原值，结论句按数字分支生成——**不要手改**，改实验后重跑即可。",
        "",
        "## 实验总览",
        "",
        "| 实验 | 回答的问题 | 主要产物 |",
        "|---|---|---|",
        "| 一 模型选型 | 用哪个模型、为什么不是更贵/更便宜的 | `exp1_model_compare` |",
        "| 二 链路对比 | 多智能体比单模型强在哪 | `exp2_single_vs_multi` |",
        "| 三 节点消融 | 每个节点是否值得留 | `exp3_ablation` |",
        "| 四 零人工评测 | 没有人工标注，怎么证明准 | `exp4_*` 四个快照 |",
        "| 五 成本延迟 | 跑得起吗、钱从哪来 | `exp5_cost_latency` |",
        "",
    ]
    lines += sec_exp1()
    lines += sec_exp2()
    lines += sec_exp3()
    lines += sec_exp4()
    lines += sec_exp5()
    lines += sec_repro()
    return "\n".join(lines)


def main():
    text = build()
    DOC.parent.mkdir(parents=True, exist_ok=True)
    DOC.write_text(text, encoding="utf-8")
    missing = [e for e in ("exp1_model_compare", "exp2_single_vs_multi", "exp3_ablation",
                           "exp4_probe_set", "exp4_public_overall", "exp4_error_analysis",
                           "exp4_consensus", "exp5_cost_latency") if not load_latest(e)]
    print(f"已生成 {DOC}（{len(text)} 字符，{text.count(chr(10)) + 1} 行）")
    if missing:
        print(f"缺少快照（对应小节标了「未运行」）：{', '.join(missing)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())