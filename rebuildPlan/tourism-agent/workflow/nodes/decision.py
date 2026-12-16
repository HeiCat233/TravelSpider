# -*- coding: utf-8 -*-
"""决策节点：材料准备 + Kimi 多维度生成。

在线路径（llm.is_live()）：
  _build_material() 把本地评论统计整理成带数字的材料 →
  composer.generate_structured() 调 Kimi 生成多维度 JSON（含联网引用）→
  返回 structured（前端卡片渲染）与纯文本 answer（对账/回放兼容）。

离线/生成失败路径：
  _fallback_decision() 保留原有的规则模板回答，保证无 Key 与单测环境可跑。
  正常在线演示不会走模板。
"""

import logging

from core import llm
from data_layer import get_repository
from workflow.nodes.base import safe

logger = logging.getLogger(__name__)

ASPECT_ORDER = ("景色", "环境", "价格", "交通", "服务",
                "卫生", "排队", "设施", "餐饮")

# 用户口语偏好 → 评论方面（个性化排序依据；命中第一个即锁定）
PREFERENCE_MAP = {
    "环境": ("亲子", "孩子", "小孩", "带娃", "儿童", "家庭",
             "安静", "清净", "隔音", "睡眠"),
    "餐饮": ("美食", "好吃", "餐饮", "早餐", "餐厅", "小吃", "吃"),
    "价格": ("便宜", "实惠", "性价比", "划算", "省钱", "预算"),
    "交通": ("交通", "地铁", "公交", "出行", "打车", "方便"),
    "设施": ("设施", "装修", "空调", "电梯", "网络", "wifi", "WiFi"),
    "卫生": ("卫生", "干净", "清洁", "整洁"),
    "服务": ("服务", "态度", "前台", "热情"),
}

# 方面 → 评论里常见的词（用于挑一句贴题的原文，避免拿错方面的评论）
ASPECT_WORDS = {
    "设施": ("空调", "电梯", "热水", "电视", "床", "房间", "设施", "装修", "隔音", "网络"),
    "卫生": ("卫生", "干净", "脏", "异味", "臭味", "床单", "毛巾", "清洁"),
    "服务": ("服务", "态度", "前台", "服务员", "接待"),
    "价格": ("价格", "贵", "收费", "性价比", "便宜", "划算"),
    "交通": ("交通", "地铁", "公交", "打车", "位置", "停车", "出行"),
    "环境": ("环境", "吵", "安静", "周边", "景观", "氛围"),
    "餐饮": ("早餐", "餐饮", "餐厅", "饭菜", "小吃", "好吃"),
    "景色": ("景色", "风景", "湖景", "山景", "景观"),
}

# 出行场景 → 对象加权（让「第一次来」「两日游」等问题不再和「哪些值得推荐」同答案）
SCENE_BOOST = (
    (("第一次", "初次", "经典", "必去", "首选"),
     {"翠湖片区酒店": 3, "南屏街片区酒店": 3, "滇池路片区酒店": 2}),
    (("夜景", "晚上", "夜市", "夜游"),
     {"南屏街片区酒店": 3, "翠湖片区酒店": 1}),
    (("美食", "小吃", "米线", "吃"),
     {"南屏街片区酒店": 2, "翠湖片区酒店": 1}),
    (("行程", "路线", "两日", "一日", "安排"),
     {"北辰片区酒店": 2, "滇池路片区酒店": 2, "南屏街片区酒店": 1}),
)

# 评论极性词过滤：避免拿「整体负面但开头夸了一句」的评论当正面依据
POS_WORDS = ("不错", "很好", "方便", "干净", "满意", "推荐", "喜欢",
             "舒适", "安静", "划算", "热情", "齐全", "优越", "便捷")
NEG_WORDS = ("差", "不好", "不行", "脏", "贵", "吵", "旧", "坏", "没有",
             "无法", "失望", "后悔", "投诉", "异味", "臭", "慢", "态度",
             "陈旧", "隔音", "不方")


def _collect(state):
    f = state.get("findings") or []
    get = lambda k: next((x for x in f if x.get("node") == k), None)
    return get("sentiment"), get("issue"), get("trend"), get("stats") or {}


def _get(state, node):
    return next((x for x in (state.get("findings") or [])
                 if x.get("node") == node), None)


def _pref_hit(query: str):
    """从问题里识别偏好方面，返回 (方面, 命中词)。"""
    for aspect, kws in PREFERENCE_MAP.items():
        for kw in kws:
            if kw in query:
                return aspect, kw
    return None, None


def _scene_boost(query: str):
    """场景词对对象的加权；返回 (加权表, 命中的场景词)。"""
    boost, word = {}, None
    for kws, table in SCENE_BOOST:
        hit = next((k for k in kws if k in query), None)
        if not hit:
            continue
        word = hit
        for name, v in table.items():
            boost[name] = max(boost.get(name, 0), v)
    return boost, word


def _review_sample(obj_name: str, polarity: str, aspect: str) -> str:
    """从评论主表挑一句该对象、该极性的原文，优先包含该方面关键词。"""
    from data_layer.loaders import load_reviews

    kws = ASPECT_WORDS.get(aspect, ())
    pool = [r for r in load_reviews()
            if r.get("object_name") == obj_name
            and r.get("overall_polarity") == polarity]
    if not pool:
        return ""

    mood = POS_WORDS if polarity == "正面" else NEG_WORDS

    def score(r):
        text = r.get("text") or ""
        return (sum(1 for k in kws if k in text),
                sum(1 for k in mood if k in text),
                1 if 12 <= len(text) <= 80 else 0,
                -abs(len(text) - 40))

    pool.sort(key=score, reverse=True)
    for r in pool:
        text = (r.get("text") or "").strip()
        if text and any(k in text for k in kws):
            return text[:60]
    return ""


def _rank_objects(pref_aspect, query=""):
    """推荐候选：有偏好按该方面好评率排序，无偏好按负面占比排序。"""
    repo = get_repository()
    profiles = repo.object_aspect_profile()
    boost, scene_word = _scene_boost(query) if not pref_aspect else ({}, None)
    rows = []
    for name in repo.list_objects():
        s = repo.count_negative_reviews(name)
        if "error" in s or not s["total"]:
            continue
        score = None
        if pref_aspect:
            d = (profiles.get(name) or {}).get(pref_aspect)
            if d and (d["pos"] + d["neg"]):
                score = (d["pos"] - d["neg"]) / float(d["pos"] + d["neg"])
        rows.append({"name": name, "ratio": s["negative_ratio"],
                     "neg": s["negative"], "total": s["total"],
                     "pref_score": score,
                     "boost": boost.get(name, 0)})
    if pref_aspect:
        rows.sort(key=lambda x: (-(x["pref_score"]
                                   if x["pref_score"] is not None else -2.0),
                                 x["ratio"], -x["total"]))
    else:
        rows.sort(key=lambda x: (x["ratio"] - x["boost"] * 2.5,
                                 x["ratio"], -x["total"]))
    return rows, profiles, scene_word


def _highlights(profiles, names):
    """给入选对象抽评论依据：最好的方面、需留意的方面、原文片段。"""
    out = []
    for name in names:
        items = [(a, d) for a, d in (profiles.get(name) or {}).items()
                 if (d["pos"] + d["neg"]) > 0]
        if not items:
            continue
        ranked_items = sorted(
            items,
            key=lambda kv: (kv[1]["pos"] - kv[1]["neg"])
            / (kv[1]["pos"] + kv[1]["neg"]),
            reverse=True)
        best = ranked_items[0]
        best2 = [a for a, _ in ranked_items[:2]]
        worst = min(items, key=lambda kv: (kv[1]["pos"] - kv[1]["neg"])
                    / (kv[1]["pos"] + kv[1]["neg"]))
        out.append({
            "name": name,
            "pos_aspect": best[0], "pos_count": best[1]["pos"],
            "pos_aspects": best2,
            "neg_aspect": worst[0], "neg_count": worst[1]["neg"],
            "pos_sample": _review_sample(name, "正面", best[0]),
            "neg_sample": _review_sample(name, "负面", worst[0]),
        })
    return out


def _build_material(state) -> str:
    """把本地统计整理成给 Kimi 的文本材料（同时充当数字对账白名单）。"""
    query = state.get("query") or ""
    intent = state.get("intent") or ""
    obj = (state.get("filters") or {}).get("object_name") or "整体"
    senti, issue, trend, _ = _collect(state)
    repo = get_repository()
    profiles = repo.object_aspect_profile()
    blocks = [f"用户问题：{query}", f"意图：{intent}；对象：{obj}"]

    # 全量对象统计
    rows = []
    for name in repo.list_objects():
        s = repo.count_negative_reviews(name)
        if "error" in s or not s["total"]:
            continue
        rows.append(f"- {name}：负面 {s['negative']} 条 / 共 {s['total']} 条"
                    f"（{s['negative_ratio']}%）")
    if rows:
        blocks.append("各对象评论统计：\n" + "\n".join(rows))

    # 偏好 / 场景命中
    pref_aspect, pref_word = _pref_hit(query)
    if pref_word:
        blocks.append(f"用户偏好：命中「{pref_word}」→ 关注方面「{pref_aspect}」")
    _boost, scene_word = _scene_boost(query)
    if scene_word:
        blocks.append(f"出行场景：命中「{scene_word}」")

    # 问题挖掘
    if issue and issue.get("issues"):
        lines = [f"问题挖掘（按{issue.get('group_by') or '方面'}）："]
        for it in (issue.get("issues") or [])[:10]:
            lines.append(f"- {it['aspect']}：{it['count']} 条")
        blocks.append("\n".join(lines))

    # 方面级抽样
    if senti:
        neg_aspects = senti.get("negative_aspects") or {}
        if neg_aspects:
            blocks.append(
                f"方面级情感抽样（{senti.get('analyzed')} 条）：负面方面 " +
                "、".join(f"{k} {v}" for k, v in list(neg_aspects.items())[:5]))

    # 趋势
    if trend and trend.get("points"):
        blocks.append(
            f"月度趋势：近 3 月负面月均 {trend.get('recent_3m_avg')} 条，"
            f"此前均值 {trend.get('prior_avg')} 条，变化 {trend.get('change_pct')}%，"
            f"预警={'是' if trend.get('alert') else '否'}")

    # 候选对象与排序
    names = []
    if intent == "recommend":
        if obj == "整体":
            ranked, _p, _w = _rank_objects(pref_aspect, query)
            names = [r["name"] for r in ranked[:3]]
            lines = ["推荐候选排序（综合负面占比与偏好/场景加权）："]
            for r in ranked[:5]:
                seg = (f"- {r['name']}：负面 {r['neg']} 条 / 共 {r['total']} 条"
                       f"（{r['ratio']}%）")
                if r.get("pref_score") is not None:
                    seg += f"，{pref_aspect}口碑分 {r['pref_score']:.2f}"
                if r.get("boost"):
                    seg += f"，场景加权 +{r['boost']}"
                lines.append(seg)
            blocks.append("\n".join(lines))
        else:
            names = [obj]
    elif intent == "overview":
        ranked, _p, _w = _rank_objects(None)
        ranked.sort(key=lambda x: (-x["ratio"], -x["total"]))
        names = [r["name"] for r in ranked[:3]]
        blocks.append("差评排序（负面占比从高到低）：\n" + "\n".join(
            f"- {r['name']}：负面 {r['neg']} 条 / 共 {r['total']} 条（{r['ratio']}%）"
            for r in ranked[:5]))
    elif obj != "整体":
        names = [obj]

    # 对象画像 + 评论原话
    for h in _highlights(profiles, names):
        blocks.append(
            f"- {h['name']}：好评方面「{h['pos_aspect']}」（{h['pos_count']} 条），"
            f"需留意「{h['neg_aspect']}」（{h['neg_count']} 条负面观点）")
        if h.get("pos_sample"):
            blocks.append(f"  - 正面原话：{h['pos_sample']}")
        if h.get("neg_sample"):
            blocks.append(f"  - 负面原话：{h['neg_sample']}")
    return "\n".join(blocks)


def _fallback_decision(state) -> dict:
    """离线/生成失败时的规则模板兜底（在线演示不走这里）。"""
    obj = (state.get("filters") or {}).get("object_name") or "整体"
    query = state.get("query") or ""
    intent = state.get("intent")
    senti, issue, trend, _ = _collect(state)

    if intent == "fact":
        web = _get(state, "websearch") or {}
        items = web.get("items") or []
        if not items:
            return {"answer": (f"「{query}」需要实时信息，本地评论数据回答不了。"
                               "联网检索暂时没有返回结果，建议换一种问法，"
                               "或改问本地数据分析类问题（推荐 / 差评 / 趋势）。"),
                    "findings": [{"node": "decision", "level": "web_empty"}]}
        lines = [f"已联网检索「{query}」，以下为公开网页摘要，仅供参考："]
        for i, it in enumerate(items[:3], 1):
            seg = f"{i}. {it.get('title', '')}"
            if it.get("snippet"):
                seg += f"：{it['snippet']}"
            if it.get("url"):
                seg += f"\n   {it['url']}"
            lines.append(seg)
        lines.append("出行前请以景区/场馆官方公告为准。")
        return {"answer": "\n".join(lines),
                "findings": [{"node": "decision", "level": "web",
                              "items": items[:3]}]}

    if intent == "overview":
        rows, profiles, _scene = _rank_objects(None)
        if not rows:
            return {"answer": "当前数据里没有可用的片区统计。",
                    "findings": [{"node": "decision", "level": "empty"}]}
        rows.sort(key=lambda x: (-x["ratio"], -x["total"]))
        top = rows[:3]
        lines = ["按本地评论统计，差评最集中的片区与游客最不满意的方面："]
        facts = []
        for i, r in enumerate(top, 1):
            items = [(a, d) for a, d in (profiles.get(r["name"]) or {}).items()
                     if d["neg"] > 0]
            worst = max(items, key=lambda kv: kv[1]["neg"]) if items else None
            seg = (f"{i}. 「{r['name']}」负面 {r['neg']} 条 / 共 {r['total']} 条"
                   f"（{r['ratio']}%）")
            sample = ""
            if worst:
                seg += f"，游客最不满的是「{worst[0]}」（{worst[1]['neg']} 条负面观点）"
                sample = _review_sample(r["name"], "负面", worst[0])
                if sample:
                    seg += f"，原话如：{sample[:40]}"
            lines.append(seg)
            facts.append({"name": r["name"], "negative": r["neg"],
                          "total": r["total"], "negative_pct": r["ratio"],
                          "worst_aspect": worst[0] if worst else "",
                          "worst_count": worst[1]["neg"] if worst else 0,
                          "worst_sample": sample})
        return {"answer": "\n".join(lines),
                "findings": [{"node": "decision", "level": "overview",
                              "facts": facts}]}

    if intent == "recommend":
        pref_aspect, pref_word = _pref_hit(query)

        if obj == "整体":
            rows, profiles, scene_word = _rank_objects(pref_aspect, query)
            if not rows:
                return {"answer": "当前数据里没有可用的片区统计，暂时无法给出推荐。",
                        "findings": [{"node": "decision", "level": "empty"}]}
            top3 = rows[:3]
            name0 = top3[0]["name"]
            lines = []
            if pref_aspect:
                lines.append(f"你提到了「{pref_word}」，我按评论里「{pref_aspect}」"
                             f"方面的口碑优先排序，推荐这几个片区：")
            elif scene_word:
                lines.append(f"结合「{scene_word}」这类出行场景，"
                             f"再按本地评论的负面占比排序，推荐这几个片区：")
            else:
                lines.append("根据本地评论统计，负面占比越低、口碑越稳的片区越值得优先考虑：")
            lines.append(f"最推荐「{name0}」：负面 {top3[0]['neg']} 条 / 共 "
                         f"{top3[0]['total']} 条（{top3[0]['ratio']}%）。")
            if len(top3) > 1:
                others = "、".join(f"「{r['name']}」（负面 {r['ratio']}%）"
                                   for r in top3[1:])
                lines.append(f"备选还有 {others}。")
            hl = _highlights(profiles, [r["name"] for r in top3])
            if hl:
                lines.append("游客评论里的真实反馈：")
                for h in hl:
                    aspects = "」「".join(h.get("pos_aspects") or [h["pos_aspect"]])
                    seg = f"- 「{h['name']}」好评集中在「{aspects}」"
                    if h["pos_sample"]:
                        seg += f"：{h['pos_sample']}"
                    if h["neg_count"]:
                        seg += (f"；需要留意的是「{h['neg_aspect']}」"
                                f"（{h['neg_count']} 条负面观点）。")
                    lines.append(seg)
            trend_points = list((trend or {}).get("points") or [])
            chg = (trend or {}).get("change_pct")
            if trend_points and chg is not None:
                avg = (trend or {}).get("recent_3m_avg")
                tail = ("近期负面在减少，适合安排出游。"
                        if chg < 0 else "近期负面在增加，建议错峰或提前做功课。")
                lines.append(f"近三个月负面评论月均 {avg} 条，较此前变化 {chg}%，{tail}")
            if any(k in query for k in ("路线", "行程", "安排", "两日", "一日", "一天")):
                seq = "、".join(f"「{r['name']}」" for r in top3)
                lines.append(f"可以这样串出路线：第一天先去 {seq} 所在的片区，"
                             f"第二天再根据实际体验灵活调整。")
            return {"answer": "\n".join(lines),
                    "findings": [{"node": "decision", "level": "recommend",
                                  "preference": pref_aspect,
                                  "facts": [
                                      {"name": r["name"], "negative": r["neg"],
                                       "total": r["total"], "negative_pct": r["ratio"]}
                                      for r in top3]}]}

        issues = list((issue or {}).get("issues") or [])
        trend_points = list((trend or {}).get("points") or [])
        profiles = get_repository().object_aspect_profile()
        hl = _highlights(profiles, [obj])

        if not issues and not trend_points and not hl:
            return {"answer": (f"当前数据里没有「{obj}」的评论统计，暂时无法给出推荐。"
                               f"可以换个片区，或问我哪个片区的问题最集中。"),
                    "findings": [{"node": "decision", "level": "empty"}]}

        parts = []
        if issues:
            total = sum(i["count"] for i in issues)
            if total:
                top = issues[0]
                neg_pct = round(top["count"] / total * 100)
                parts.append(f"根据本地数据统计，「{obj}」值得去的依据："
                             f"负面高频问题最集中在「{top['aspect']}」"
                             f"（{top['count']} 条，占已归类负面观点的 {neg_pct}%）。")
        if hl:
            h = hl[0]
            if h["pos_sample"]:
                aspects = "」「".join(h.get("pos_aspects") or [h["pos_aspect"]])
                parts.append(f"游客评论里对「{obj}」的正面反馈集中在"
                             f"「{aspects}」：{h['pos_sample']}。")
            if h["neg_count"]:
                parts.append(f"需要留意的是「{h['neg_aspect']}」"
                             f"（{h['neg_count']} 条负面观点）。")
        if trend_points:
            chg = (trend or {}).get("change_pct")
            avg = (trend or {}).get("recent_3m_avg")
            if chg is not None:
                tail = ("近期负面在减少，适合前往。"
                        if chg < 0 else
                        "近期负面在增加，建议错峰或提前做功课。")
                parts.append(f"近三个月负面评论月均 {avg} 条，较此前变化 {chg}%，{tail}")
        adv = []
        if issues:
            top = issues[0]
            adv = [
                f"因为「{top['aspect']}」的负面占比相对可控（{top['count']} 条），"
                f"推荐作为备选目的地纳入行程。",
                "建议关注差评中提到的具体问题，出行前与店家确认相关情况。",
            ]
        answer = "".join(p if p.endswith(("。", "！", "？")) else p + "。"
                         for p in parts)
        if adv:
            answer += "\n\n推荐理由：\n" + "\n".join(f"{i + 1}. {a}"
                                                     for i, a in enumerate(adv))
        return {"answer": answer,
                "findings": [{"node": "decision", "level": "recommend"}]}

    # 单对象诊断 / 趋势
    focus = next((a for a in ASPECT_ORDER if a in query), None)
    issues = list((issue or {}).get("issues") or [])
    if focus:
        issues.sort(key=lambda i: (i["aspect"] != focus, -i["count"]))

    facts, lines, pct = [], [], None
    if issues:
        top = issues[0]
        total = sum(i["count"] for i in issues)
        pct = round(top["count"] / max(total, 1) * 100)
        if focus and top["aspect"] == focus:
            lines.append(f"关于「{focus}」：负面观点 {top['count']} 条，"
                         f"占已归类负面观点的 {pct}%。")
            rest = max((i for i in issues if i["aspect"] != focus),
                       key=lambda i: i["count"], default=None)
            if rest and rest["count"] > top["count"]:
                lines.append(f"整体上数量最多的是「{rest['aspect']}」（{rest['count']} 条）。")
        else:
            lines.append(f"负面问题最集中在「{top['aspect']}」（{top['count']} 条，"
                         f"占已归类负面观点的 {pct}%）。")
            if len(issues) > 1:
                lines.append(f"其次是「{issues[1]['aspect']}」（{issues[1]['count']} 条）。")
        facts.append({"aspect": top["aspect"], "count": top["count"], "pct": pct})
    if senti and senti.get("negative_aspects"):
        lines.append(f"抽样 {senti.get('analyzed')} 条评论做方面级分析，"
                     f"负面集中在：{'、'.join(list(senti['negative_aspects'])[:3])}。")
    if trend and trend.get("points"):
        chg = trend["change_pct"]
        tail = ("，已达到预警阈值。" if trend.get("alert")
                else "，呈明显下降。" if chg <= -30 else "，未见明显异常。")
        lines.append(f"近三个月负面评论月均 {trend['recent_3m_avg']} 条，"
                     f"较此前均值变化 {chg}%{tail}")

    if not lines:
        repo = get_repository()
        if obj not in repo.list_objects():
            covered = "、".join(repo.list_objects()[:5])
            answer = (f"当前数据里没有「{obj}」的评论。系统覆盖的对象包括：{covered} 等，"
                      f"共 {len(repo.list_objects())} 个，可以换个对象再问。")
        else:
            answer = f"「{obj}」名下没有可用的评论数据。"
        return {"answer": answer,
                "findings": [{"node": "decision", "level": "empty"}]}

    advisories = []
    if issues:
        top = issues[0]
        advisories = [
            f"针对{top['aspect']}问题，建议优先排查高频投诉点并限期整改。",
            "对已识别的高频问题，建议在页面公示整改进度以便游客预期管理。",
        ]

    if obj != "整体" and lines:
        lines[0] = f"在{obj}，" + lines[0]

    answer = "".join(lines)
    if advisories:
        answer += "\n\n改进建议：\n" + "\n".join(f"{i + 1}. {a}"
                                                 for i, a in enumerate(advisories))
    return {"answer": answer,
            "findings": [{"node": "decision", "advisories": advisories,
                          "top_share_pct": pct}]}


@safe("decision")
def decision_node(state):
    intent = state.get("intent")
    query = state.get("query") or ""
    obj = (state.get("filters") or {}).get("object_name") or "整体"

    if intent == "direct":
        return {"answer": "这个问题不在本系统的分析范围内。我目前只做昆明文旅评论的方面级情感分析，"
                          "可以问我：某个片区的游客主要抱怨什么、某个对象的负面评论是否在变多、"
                          "哪个片区的问题最集中；门票/开放时间这类事实问题我会联网检索。",
                "findings": [{"node": "decision", "level": "out_of_scope"}]}

    material = _build_material(state)
    web = _get(state, "websearch") or {}
    items = web.get("items") or []

    if llm.is_live():
        try:
            from workflow.nodes.composer import (generate_structured,
                                                  structured_to_text)
            st = generate_structured(query, intent, obj, material, items)
            if st:
                return {
                    "answer": structured_to_text(st),
                    "structured": st,
                    "findings": [{"node": "decision", "level": intent,
                                  "material": material,
                                  "source_count": len(st.get("sources") or [])}],
                }
        except Exception as exc:  # 生成失败退回规则兜底，不让整条链路挂掉
            logger.warning("composer 生成失败，回退规则模板：%s", exc)

    return _fallback_decision(state)
