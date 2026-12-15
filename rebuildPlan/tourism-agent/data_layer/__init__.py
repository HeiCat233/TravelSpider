# -*- coding: utf-8 -*-
"""数据层：CSV 装载、行转换、Repository 接口。上层只认接口，不认文件。"""

from data_layer.loaders import load_aspects, load_reviews, reviews_from_rows
from data_layer.repository import CsvRepository, Repository, get_repository

__all__ = ["load_reviews", "load_aspects", "reviews_from_rows",
           "Repository", "CsvRepository", "get_repository"]