# -*- coding: utf-8 -*-
"""
Supervisor：意图识别 + 任务拆解。

有 key 时用结构化输出让模型判断；没有 key 时用关键词规则。
两条路径都必须返回同样的三样东西：intent / filters / plan。
路由只认 plan，不认模型的自由发挥 —— 这是实验可复现的前提。
模型漏步骤时用规则补齐（实测它会把「最近」漏掉、不排 trend），补位规则写在 supervisor() 里。
"""

import time

from core import llm
from data_layer import get_repository

TREND_KW = ("趋势", "变化", "最近", "预警", "上升", "下降", "波动", "越来越", "恶化",
            "变多", "变少", "增多", "减少", "加重", "好转")
ISSUE_KW = ("抱怨", "问题", "吐槽", "不满", "差评", "投诉", "毛病")
OVERVIEW_KW = ("哪个", "哪些", "对比", "比较", "全区", "总体", "汇总")
RECOMMEND_KW = ("推荐", "值得去", "必去", "安排", "路线", "去哪里",
                "去哪玩", "好玩", "行程")
# 事实/时效型问题：本地评论数据回答不了，走联网检索补充
FACT_KW = ("门票", "票价", "多少钱", "价格多少", "开放时间", "营业时间",
           "几点开门", "几点关门", "地址", "电话", "天气", "怎么去",
           "如何到达", "怎么坐车", "公交", "地铁", "预约", "官网",
           "要钱吗", "免费吗", "停车")

INTENT_DESC = {
    "single_object": "针对单个文旅对象的诊断（抱怨什么、评价如何）",
    "trend_alert": "时间维度的变化或预警（最近有没有变差）",
    "overview": "跨对象的比较或整体盘点",
    "recommend": "基于本地数据统计的景点推荐（负面占比越低越值得去）",
    "fact": "门票/开放时间/交通/天气等事实型问题（需要联网检索）",
    "direct": "不需要查数据，直接回答",
}

SYSTEM = (
    "你是文旅分析系统的调度器。判断用户问题属于哪类意图，并拆出执行计划。"
    "只输出 JSON，不要解释。"
)

USER_TMPL = """可用的文旅对象（名称必须原样使用）：
%s

意图类型：
- single_object：针对单个对象的诊断
- trend_alert：时间变化或预警
- overview：跨对象比较或整体盘点
- recommend：根据统计数据推荐值得去的地方
- fact：事实型问题（门票、开放时间、交通、天气），需要联网检索
- direct：不需要查数据

可选的执行步骤：
- sentiment：对该对象的评论做方面级情感分析
- issue：统计负面方面排行，找出高频问题
- trend：按月统计负面评论变化
- websearch：对事实信息做联网检索

输出 JSON：{"intent":"single_object","object_name":"对象名或null","steps":["sentiment","issue"]}

用户问题：%s"""


# 口语景点名 → 数据层对象名（用户问题里的常见叫法，统一映射到已入库的片区对象）
OBJECT_ALIAS = {
    "翠湖": "翠湖片区酒店",
    "石林": "石林景区周边民宿",
    "西山": "西山脚下民宿",
    "滇池": "滇池路片区酒店",
    "世博园": "世博园片区酒店",
    "长水机场": "长水机场片区酒店",
    "长水": "长水机场片区酒店",
    "北辰": "北辰片区酒店",
    "南屏街": "南屏街片区酒店",
    "南屏": "南屏街片区酒店",
    "呈贡": "呈贡大学城酒店",
    "昆明站": "昆明站片区酒店",
}


def _pick_object(query: str, objects: list[str]):
    hits = [o for o in objects if o in query]
    return max(hits, key=len) if hits else None


def _normalize_object(query: str, obj) -> str | None:
    """先按别名把口语景点名归一成数据层对象名；找不到再退回对象全名。"""
    if obj:
        return obj
    for alias, full in OBJECT_ALIAS.items():
        if alias in query:
            return full
    return None


def _plan_by_rules(query: str, obj) -> tuple[str, list[str]]:
    has_trend = any(k in query for k in TREND_KW)
    has_issue = any(k in query for k in ISSUE_KW)
    has_overview = any(k in query for k in OVERVIEW_KW) and not obj
    has_recommend = any(k in query for k in RECOMMEND_KW)
    has_fact = any(k in query for k in FACT_KW)

    if has_recommend:
        # 推荐类问题：负面越少越值得去，「必去/值得去」再补 trend 看近三月变化
        steps = ["issue"] + (["trend"] if ("必去" in query or "值得去" in query) else []) + ["decision"]
        return "recommend", steps
    if has_overview:
        return "overview", (["issue", "trend"] if has_trend else ["issue"]) + ["decision"]
    if has_trend:
        return "trend_alert", ["trend", "issue", "decision"]
    if has_fact:
        return "fact", ["websearch", "decision"]
    if obj:
        # 单对象诊断默认带问题挖掘；用户没提细粒度诉求时情感分析也一起做
        return "single_object", ["sentiment", "issue", "decision"]
    return "direct", ["decision"]


def _plan_by_llm(query: str, objects: list[str]):
    raw = llm.chat_json(SYSTEM, USER_TMPL % ("、".join(objects), query))
    intent = raw.get("intent") if raw.get("intent") in INTENT_DESC else "single_object"
    obj = raw.get("object_name")
    steps = [s for s in (raw.get("steps") or [])
             if s in ("sentiment", "issue", "trend", "websearch")]
    if not steps:
        steps = ["issue"]
    return intent, steps + ["decision"], obj


ORDER = {"sentiment": 0, "issue": 1, "trend": 2, "websearch": 3}

_OBJ_SUFFIX = ("片区酒店", "景区周边民宿", "脚下民宿", "大学城酒店")
_PREF_WORDS = ("亲子", "带娃", "孩子", "美食", "小吃", "米线", "性价比",
               "便宜", "实惠", "地铁", "交通", "安静", "夜景", "拍照",
               "住宿", "温泉", "徒步")


def _short_obj(obj) -> str:
    """把数据层对象名（如「翠湖片区酒店」）压成检索用的地名。"""
    if not obj:
        return "昆明"
    name = str(obj)
    for suf in _OBJ_SUFFIX:
        if name.endswith(suf):
            name = name[:-len(suf)]
            break
    return name or "昆明"


def _build_search_queries(query: str, obj, intent: str) -> list[str]:
    """按意图生成 1~3 条联网检索词；事实型直接用用户原问题。"""
    if intent == "direct":
        return []
    if intent == "fact":
        return [query]
    name = _short_obj(obj)
    if intent == "recommend":
        qs = [f"{name} 景点 门票 开放时间 交通 攻略",
              f"{name} 周边 美食 游玩 推荐"]
    elif intent == "overview":
        qs = [f"{name} 景区 差评 吐槽 避坑", f"{name} 旅游 投诉 踩雷 最新"]
    elif intent == "trend_alert":
        qs = [f"{name} 旅游 最新 动态", f"{name} 评价 近期 变化"]
    else:
        qs = [f"{name} 值得去吗 最新评价", f"{name} 门票 开放时间 交通"]
    pref = next((w for w in _PREF_WORDS if w in query), None)
    if pref:
        qs.append(f"{name} {pref} 推荐" if name == "昆明"
                  else f"昆明 {name} {pref} 推荐")
    out = []
    for q in qs:
        if q not in out:
            out.append(q)
    return out[:3]


def _order(steps: list[str]) -> list[str]:
    """步骤顺序必须和图里的边一致：sentiment → issue → trend，否则条件边会跳步。"""
    seen, out = set(), []
    for s in sorted(steps, key=lambda x: ORDER.get(x, 9)):
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def supervisor(state) -> dict:
    t0 = time.time()
    query = state.get("query", "")
    objects = get_repository().list_objects()
    obj = _normalize_object(query, _pick_object(query, objects))
    engine = "rule"
    plan_note = None

    if llm.is_live():
        try:
            intent, plan, obj_llm = _plan_by_llm(query, objects)
            obj = _normalize_object(query, obj_llm if obj_llm in objects else obj)
            engine = llm.model_name()
        except Exception as exc:
            intent, plan = _plan_by_rules(query, obj)
            plan_note = f"supervisor 调用模型失败，已降级规则：{exc}"
    else:
        intent, plan = _plan_by_rules(query, obj)

    # 事实类问题一律走联网检索，即使模型判成单对象诊断
    if (any(k in query for k in FACT_KW)
            and not any(k in query for k in RECOMMEND_KW)):
        intent, plan = "fact", ["websearch", "decision"]

    # direct 意图不查数据
    if intent == "fact":
        plan = ["websearch", "decision"]
    elif intent == "direct":
        plan = ["decision"]
    else:
        # 模型偶尔漏步骤，用规则补齐硬性要求
        steps = [s for s in plan if s in ORDER]
        if isinstance(obj, str) and obj:
            steps.append("issue")
        if any(k in query for k in TREND_KW):
            steps.append("trend")
        # 所有非 direct 意图都补一轮联网检索，给多维度回答提供实时材料
        steps.append("websearch")
        plan = _order(steps) + ["decision"]
        # 推荐类问题补 trend：负面变化是"值不值得去"的重要参考
        if intent == "recommend" and "trend" not in plan:
            plan = _order(steps + ["trend"]) + ["decision"]
        # 问「最近/变化」就该算趋势类问题，模型判成 single_object 时以规则为准
        if "trend" in plan and intent == "single_object" \
                and any(k in query for k in TREND_KW):
            intent = "trend_alert"

    out = {
        "intent": intent,
        "plan": plan,
        "filters": {"object_name": obj},
        "search_queries": _build_search_queries(query, obj, intent),
        "trace": [{"node": "supervisor", "ok": True, "engine": engine,
                   "intent": intent, "object": obj, "plan": plan,
                   "ms": int((time.time() - t0) * 1000)}],
    }
    if plan_note:
        out["warnings"] = [plan_note]
    return out
