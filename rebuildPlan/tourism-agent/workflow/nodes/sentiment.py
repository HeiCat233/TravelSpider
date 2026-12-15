# -*- coding: utf-8 -*-
"""情感分析节点：抽样若干条评论走 ABSA，产出方面负面分布。

抽样数来自 config（默认 8）：在线演示要快，全量分析属于离线跑批。
"""

from collections import Counter

from absa import analyze_reviews
from config.settings import settings
from core import llm
from data_layer import get_repository, reviews_from_rows
from workflow.nodes.base import safe


@safe("sentiment")
def sentiment_node(state):
    obj = (state.get("filters") or {}).get("object_name")
    rows = get_repository().query_reviews(object_name=obj, limit=settings.sample_per_query)
    if not rows:
        return {"findings": [{"node": "sentiment", "analyzed": 0, "note": "无匹配评论"}]}

    # 演示链路提速：方面抽取固定走规则基线（8 条评论逐条调 LLM 会耗时 4 分钟），
    # supervisor 意图识别与 decision 建议仍走真实模型，ABSA 对照实验另走离线批。
    results = analyze_reviews(reviews_from_rows(rows), force_rules=True)
    neg, pos = Counter(), Counter()
    for r in results:
        for a in r.aspects:
            (neg if a.sentiment == "negative" else pos)[a.aspect] += 1

    total_aspects = sum(len(r.aspects) for r in results)
    return {"findings": [{
        "node": "sentiment",
        "analyzed": len(results),
        "engine": results[0].model if results else "",
        "aspects_per_review": round(total_aspects / max(len(results), 1), 2),
        "negative_aspects": dict(neg.most_common(6)),
        "positive_aspects": dict(pos.most_common(4)),
    }]}
