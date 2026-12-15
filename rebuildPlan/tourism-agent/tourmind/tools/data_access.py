# -*- coding: utf-8 -*-
"""
兼容层：旧路径 `tourmind.tools.data_access` 保留，实际实现已搬到 `data_layer/`。

新代码用：
    from data_layer import get_repository
    repo = get_repository()
    repo.query_reviews(object_name="...", limit=8)
"""

from data_layer.repository import get_repository


def query_reviews(*args, **kwargs):
    return get_repository().query_reviews(*args, **kwargs)


def analyze_trends(*args, **kwargs):
    return get_repository().analyze_trends(*args, **kwargs)


def mine_issues(*args, **kwargs):
    return get_repository().mine_issues(*args, **kwargs)


def list_objects() -> list[str]:
    return get_repository().list_objects()


def count_negative_reviews(object_name: str) -> dict:
    return get_repository().count_negative_reviews(object_name)