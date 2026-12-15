"""手写 TF-IDF + 余弦相似度。

公式：
    tf(t,d)  = 词 t 在文档 d 中的出现次数 / 文档总词数
    idf(t)   = ln((N + 1) / (df(t) + 1)) + 1       平滑，避免除零
    w(t,d)   = tf * idf，再对整条向量做 L2 归一
    cos(a,b) = a · b        （已归一，点积即余弦）

复杂度：构建 O(N·L)，查询 O(V)。
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

import numpy as np

from processing.text import tokenize


@dataclass
class TfidfModel:
    vocabulary: dict[str, int] = field(default_factory=dict)
    idf: np.ndarray = field(default_factory=lambda: np.zeros(0))
    doc_count: int = 0
    max_features: int = 3000

    def fit(self, documents: list[list[str]]) -> "TfidfModel":
        self.doc_count = len(documents)
        df_counter: Counter[str] = Counter()
        for tokens in documents:
            df_counter.update(set(tokens))

        # 按文档频率降序取前 max_features 个词
        items = sorted(df_counter.items(), key=lambda kv: (-kv[1], kv[0]))
        if self.max_features and len(items) > self.max_features:
            items = items[: self.max_features]

        self.vocabulary = {term: idx for idx, (term, _) in enumerate(items)}
        idf = np.zeros(len(self.vocabulary), dtype=np.float64)
        for term, idx in self.vocabulary.items():
            df = df_counter[term]
            idf[idx] = math.log((self.doc_count + 1) / (df + 1)) + 1.0
        self.idf = idf
        return self

    def transform_one(self, tokens: list[str]) -> np.ndarray:
        vector = np.zeros(len(self.vocabulary), dtype=np.float64)
        if not tokens:
            return vector
        counts = Counter(tokens)
        total = len(tokens)
        for term, count in counts.items():
            idx = self.vocabulary.get(term)
            if idx is None:
                continue
            vector[idx] = (count / total) * self.idf[idx]
        norm = np.linalg.norm(vector)
        return vector / norm if norm > 0 else vector

    def transform(self, documents: list[list[str]]) -> np.ndarray:
        """逐行填进预分配矩阵。

        不能用 np.vstack 逐条拼：三万条 × 3000 维 float64 就是 720MB，
        还要先为每条分配临时数组。预分配一次只多花一块内存。
        """
        rows, vocab = len(documents), len(self.vocabulary)
        if rows == 0 or vocab == 0:
            return np.zeros((rows, vocab), dtype=np.float64)
        matrix = np.zeros((rows, vocab), dtype=np.float64)
        for i, tokens in enumerate(documents):
            if not tokens:
                continue
            total = len(tokens)
            for term, count in Counter(tokens).items():
                idx = self.vocabulary.get(term)
                if idx is not None:
                    matrix[i, idx] = (count / total) * self.idf[idx]
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        matrix /= norms
        return matrix

    def sum_vectors(self, documents: list[list[str]]) -> np.ndarray:
        """全语料权重和，用于关键词榜。

        只需要一列累加结果，不需要把所有文档向量同时放进内存。
        """
        aggregate = np.zeros(len(self.vocabulary), dtype=np.float64)
        for tokens in documents:
            if not tokens:
                continue
            total = len(tokens)
            for term, count in Counter(tokens).items():
                idx = self.vocabulary.get(term)
                if idx is not None:
                    aggregate[idx] += (count / total) * self.idf[idx]
        return aggregate

    def top_terms(self, vector: np.ndarray, k: int = 10) -> list[tuple[str, float]]:
        if vector.size == 0:
            return []
        reverse = {idx: term for term, idx in self.vocabulary.items()}
        order = np.argsort(-vector)[:k]
        return [(reverse[int(i)], float(vector[int(i)])) for i in order if vector[int(i)] > 0]


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    return float(np.dot(a, b) / denom) if denom else 0.0


def build_model(texts: list[str], max_features: int = 3000) -> tuple[TfidfModel, np.ndarray]:
    docs = [tokenize(text) for text in texts]
    model = TfidfModel(max_features=max_features).fit(docs)
    return model, model.transform(docs)


def top_keywords(texts: list[str], k: int = 50, max_features: int = 3000) -> list[tuple[str, float]]:
    """全语料关键词：所有文档向量求和后取权重最高的 k 个词（免矩阵）。"""
    docs = [tokenize(text) for text in texts]
    model = TfidfModel(max_features=max_features).fit(docs)
    aggregate = model.sum_vectors(docs)
    if aggregate.size == 0:
        return []
    reverse = {idx: term for term, idx in model.vocabulary.items()}
    order = np.argsort(-aggregate)[:k]
    return [(reverse[int(i)], float(aggregate[int(i)])) for i in order if aggregate[int(i)] > 0]
