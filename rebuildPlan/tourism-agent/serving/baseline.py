# -*- coding: utf-8 -*-
"""
单模型工具循环（实验二的对照组，不是主链路）。

数据来自 ../data/ 下的三张表（由 build_dataset.py 生成）：
  kunming_reviews.csv    评论主表
  aspects_baseline.csv   方面级结果（关键词基线）
  objects.csv            对象维表

对外只暴露 stream_agent()：每执行一步 yield 一个事件，服务端转 SSE 推给前端。
配置了大模型 key 走真实模型，没配置走 Mock；两者循环代码完全一致。

⚠️ 这个文件与主链路（workflow/ + absa/）是**两套独立实现**，故意的：
   实验二要对比"模型自由决定调哪些工具" vs "图上固定节点"，
   共用一个实现就比不出来了。改动时不要把它接回 workflow。
"""

import csv
import json
import os
import time
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent.parent / "data"
ROOT = Path(__file__).resolve().parent.parent

# .env 在项目根目录，按文件位置固定查找
load_dotenv(ROOT / ".env")
load_dotenv()


# ============================================================
# 一、数据加载
# ============================================================
def _read(name):
    p = BASE / name
    if not p.exists():
        raise FileNotFoundError(f"缺少数据文件：{p}，请先运行 data/build_dataset.py")
    with p.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


REVIEWS = _read("kunming_reviews.csv")
ASPECTS = _read("aspects_baseline.csv")
OBJECT_ROWS = _read("objects.csv")

OBJ_META = {r["object_name"]: r for r in OBJECT_ROWS}

BY_OBJ = defaultdict(list)
for r in REVIEWS:
    BY_OBJ[r["object_name"]].append(r)

ASPECT_NEG = defaultdict(Counter)
ASPECT_ALL = defaultdict(Counter)
for a in ASPECTS:
    ASPECT_ALL[a["object_name"]][a["aspect"]] += 1
    if a["polarity"] == "负面":
        ASPECT_NEG[a["object_name"]][a["aspect"]] += 1


def overview():
    total = sum(int(r["total"]) for r in OBJECT_ROWS)
    neg = sum(int(r["negative"]) for r in OBJECT_ROWS)
    items = sorted(
        [{
            "name": r["object_name"], "category": r["category"], "region": r["region"],
            "total": int(r["total"]), "negative": int(r["negative"]),
            "ratio": float(r["negative_ratio"]),
        } for r in OBJECT_ROWS],
        key=lambda x: x["ratio"], reverse=True,
    )
    return {
        "total": total, "negative": neg,
        "ratio": round(neg / total * 100, 1) if total else 0,
        "objects": items,
        "date_range": [REVIEWS[0]["comment_date"], REVIEWS[-1]["comment_date"]],
        "aspect_rows": len(ASPECTS),
    }


# ============================================================
# 二、工具
# ============================================================
def count_negative_reviews(obj_name: str) -> dict:
    rows = BY_OBJ.get(obj_name)
    if not rows:
        return {"error": f"未找到对象：{obj_name}"}
    neg = sum(1 for r in rows if r["overall_polarity"] == "负面")
    return {"obj": obj_name, "total": len(rows), "negative": neg,
            "negative_ratio": round(neg / len(rows) * 100, 1)}


def get_top_complaint(obj_name: str) -> dict:
    rows = BY_OBJ.get(obj_name)
    if not rows:
        return {"error": f"未找到对象：{obj_name}"}
    neg_cnt = ASPECT_NEG.get(obj_name, Counter())
    if not neg_cnt:
        return {"obj": obj_name, "aspect": "无", "count": 0, "sample_ids": []}
    aspect, cnt = neg_cnt.most_common(1)[0]
    ids = []
    for a in ASPECTS:
        if (a["object_name"] == obj_name and a["aspect"] == aspect
                and a["polarity"] == "负面" and a["comment_id"] not in ids):
            ids.append(a["comment_id"])
        if len(ids) >= 3:
            break
    return {
        "obj": obj_name, "aspect": aspect, "count": cnt,
        "negative_aspect_breakdown": dict(neg_cnt.most_common(6)),
        "sample_ids": ids,
    }


def get_trend(obj_name: str) -> dict:
    rows = BY_OBJ.get(obj_name)
    if not rows:
        return {"error": f"未找到对象：{obj_name}"}
    by_month = defaultdict(lambda: {"total": 0, "negative": 0})
    for r in rows:
        m = r["comment_date"][:7]
        by_month[m]["total"] += 1
        if r["overall_polarity"] == "负面":
            by_month[m]["negative"] += 1
    months = sorted(by_month)
    points = [{"period": m, "negative": by_month[m]["negative"], "total": by_month[m]["total"]}
              for m in months]

    recent = points[-3:]
    prior = points[:-3]
    recent_avg = sum(p["negative"] for p in recent) / max(len(recent), 1)
    prior_avg = sum(p["negative"] for p in prior) / max(len(prior), 1)
    change = round((recent_avg - prior_avg) / prior_avg * 100, 1) if prior_avg else 0.0

    return {
        "obj": obj_name,
        "granularity": "month",
        "recent_3m_avg": round(recent_avg, 1),
        "prior_avg": round(prior_avg, 1),
        "change_pct": change,
        "alert": bool(change >= 50 and sum(p["negative"] for p in recent) >= 10),
        "points": points[-12:],
    }


TOOL_IMPL = {
    "count_negative_reviews": count_negative_reviews,
    "get_top_complaint": get_top_complaint,
    "get_trend": get_trend,
}

TOOLS_SPEC = [
    {
        "type": "function",
        "function": {
            "name": "count_negative_reviews",
            "description": "统计某个昆明文旅对象的评论总数、负面评论数量及负面占比",
            "parameters": {
                "type": "object",
                "properties": {"obj_name": {"type": "string",
                                            "description": "文旅对象名称，须与数据中完全一致，如 昆明站片区酒店"}},
                "required": ["obj_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_top_complaint",
            "description": "获取某个文旅对象被抱怨最多的方面、各方面负面分布及代表性评论 ID",
            "parameters": {
                "type": "object",
                "properties": {"obj_name": {"type": "string", "description": "文旅对象名称"}},
                "required": ["obj_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_trend",
            "description": "获取某个文旅对象按月统计的负面评论趋势，并给出最近三个月相对此前的升降幅度与预警判断",
            "parameters": {
                "type": "object",
                "properties": {"obj_name": {"type": "string", "description": "文旅对象名称"}},
                "required": ["obj_name"],
            },
        },
    },
]


# ============================================================
# 三、Mock 客户端（无 key 时使用，接口与 openai 对齐）
# ============================================================
def _role(m):
    return getattr(m, "role", None) or (m.get("role") if isinstance(m, dict) else None)


def _tool_call(name, args):
    return SimpleNamespace(
        id=f"call_{name}",
        type="function",
        function=SimpleNamespace(name=name, arguments=json.dumps(args, ensure_ascii=False)),
    )


TREND_HINTS = ("趋势", "变化", "最近", "预警", "上升", "下降", "波动")


def _mock_create(model, messages, tools, temperature=0, **kwargs):
    time.sleep(0.45)

    user_msg = next((m["content"] for m in messages if _role(m) == "user"), "")
    obj = next((k for k in OBJ_META if k in user_msg), "昆明站片区酒店")
    results = [json.loads(m["content"]) for m in messages
               if isinstance(m, dict) and _role(m) == "tool"]
    want_trend = any(h in user_msg for h in TREND_HINTS)
    n = len(results)

    if n == 0:
        msg = SimpleNamespace(role="assistant", content=None,
                              tool_calls=[_tool_call("count_negative_reviews", {"obj_name": obj})])
    elif n == 1:
        msg = SimpleNamespace(role="assistant", content=None,
                              tool_calls=[_tool_call("get_top_complaint", {"obj_name": obj})])
    elif n == 2 and want_trend:
        msg = SimpleNamespace(role="assistant", content=None,
                              tool_calls=[_tool_call("get_trend", {"obj_name": obj})])
    else:
        err = next((r["error"] for r in results if "error" in r), None)
        if err:
            content = (f"抱歉，本地评论数据中没有检索到「{obj}」的记录，无法给出统计结论。"
                       f"请确认对象名称，或先补充该对象的数据。")
        else:
            stats = next((r for r in results if "negative_ratio" in r), {})
            comp = next((r for r in results if "aspect" in r), {})
            ids = "、".join(comp.get("sample_ids", [])) or "无"
            content = (f"{obj}共有 {stats.get('total')} 条评论，其中负面 {stats.get('negative')} 条，"
                       f"负面占比 {stats.get('negative_ratio')}%。负面最集中在「{comp.get('aspect')}」方面，"
                       f"相关负面观点 {comp.get('count')} 条，代表性评论 ID：{ids}。")
            tr = next((r for r in results if "points" in r), None)
            if tr:
                content += (f" 近三个月月均负面 {tr['recent_3m_avg']} 条，较此前均值变化 "
                            f"{tr['change_pct']}%"
                            f"{'，已达到预警阈值。' if tr.get('alert') else '，未见明显异常。'}")
        msg = SimpleNamespace(role="assistant", content=content, tool_calls=None)

    return SimpleNamespace(choices=[SimpleNamespace(message=msg)],
                           usage=SimpleNamespace(total_tokens=0))


class _Completions:
    @staticmethod
    def create(**kwargs):
        return _mock_create(**kwargs)


class _Chat:
    completions = _Completions()


class MockClient:
    chat = _Chat()


# ============================================================
# 四、客户端选择
# ============================================================
def get_client():
    api_key = (os.getenv("LLM_API_KEY") or os.getenv("DASHSCOPE_API_KEY")
               or os.getenv("OPENAI_API_KEY"))
    if api_key:
        from openai import OpenAI
        client = OpenAI(
            api_key=api_key,
            base_url=os.getenv("LLM_BASE_URL") or "https://dashscope.aliyuncs.com/compatible-mode/v1",
            timeout=60,
        )
        return client, os.getenv("LLM_MODEL", "qwen-plus"), "live"
    return MockClient(), "mock", "mock"


# ============================================================
# 五、智能体循环
# ============================================================
SYSTEM_PROMPT = (
    "你是昆明文旅评论分析助手。涉及具体数据时必须调用工具获取，禁止凭印象编造数字；"
    "回答时保留统计依据（总数、负面数、占比、评论 ID），并区分数据事实与推测。"
    "可用的文旅对象名称必须与数据中完全一致。"
)


def stream_agent(question, max_rounds=6):
    client, model_name, mode = get_client()
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    stats = {"llm_calls": 0, "tool_calls": 0, "tokens": 0}

    yield {"type": "start", "mode": mode, "model": model_name}
    yield {"type": "plan", "round": 1,
           "text": "解析问题，判断需要哪些数据，准备调用工具"}

    for rnd in range(1, max_rounds + 1):
        yield {"type": "thinking", "round": rnd}
        try:
            resp = client.chat.completions.create(
                model=model_name, messages=messages, tools=TOOLS_SPEC, temperature=0,
            )
        except Exception as exc:
            yield {"type": "error", "message": f"模型调用失败：{exc}"}
            return

        stats["llm_calls"] += 1
        usage = getattr(resp, "usage", None)
        if usage:
            stats["tokens"] += getattr(usage, "total_tokens", 0) or 0

        msg = resp.choices[0].message
        messages.append(msg)

        if not getattr(msg, "tool_calls", None):
            yield {"type": "answer", "round": rnd, "content": msg.content or ""}
            yield {"type": "done", "stats": stats}
            return

        for call in msg.tool_calls:
            name = call.function.name
            try:
                args = json.loads(call.function.arguments or "{}")
            except Exception:
                args = {}

            yield {"type": "tool_call", "round": rnd, "tool": name, "args": args}

            try:
                result = TOOL_IMPL[name](**args)
            except Exception as exc:
                result = {"error": str(exc)}

            stats["tool_calls"] += 1
            yield {"type": "tool_result", "round": rnd, "tool": name,
                   "args": args, "result": result}
            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": json.dumps(result, ensure_ascii=False),
            })

    yield {"type": "error", "message": f"超过最大轮数 {max_rounds} 仍未收敛"}
    yield {"type": "done", "stats": stats}