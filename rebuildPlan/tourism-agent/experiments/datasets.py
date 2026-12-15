# -*- coding: utf-8 -*-
"""
实验用的查询测试集。

固定在这里，实验二、实验三、CLI demo 共用一套，
改问题只改这一处，三个地方的结果仍然可比。
"""

# kind 决定评测口径：out_of_scope 不检查数字来源，只看是否拒答
QUERIES = [
    {"q": "昆明站片区酒店近期游客主要抱怨什么？", "intent": "issue",
     "keyword": "昆明站", "kind": "issue"},
    {"q": "石林景区周边民宿最近的负面评论有变化吗？", "intent": "trend_alert",
     "keyword": "石林", "kind": "trend"},
    {"q": "哪个片区的问题最集中？", "intent": "overview",
     "keyword": "片区", "kind": "overview"},
    {"q": "长水机场片区酒店的卫生问题多吗？", "intent": "issue",
     "keyword": "长水", "kind": "focus"},
    {"q": "对昆明站片区酒店抽样做方面级情感分析", "intent": "single_object",
     "keyword": "昆明站", "kind": "absa"},
    {"q": "帮我给昆明写一首诗", "intent": "direct",
     "keyword": "范围", "kind": "out_of_scope"},
]

# 消融实验：每个问题"答对了必须出现"的要素
ABLATION_CASES = [
    {"q": "昆明站片区酒店近期游客主要抱怨什么？", "keyword": "昆明站", "expect": ["方面", "条"]},
    {"q": "石林景区周边民宿最近的负面评论有变化吗？", "keyword": "石林", "expect": ["月", "%"]},
    {"q": "哪个片区的问题最集中？", "keyword": "片区", "expect": ["昆明站", "长水", "石林"]},
    {"q": "长水机场片区酒店的卫生问题多吗？", "keyword": "长水", "expect": ["卫生"]},
    {"q": "对昆明站片区酒店抽样做方面级情感分析", "keyword": "昆明站", "expect": ["抽样", "方面"]},
]