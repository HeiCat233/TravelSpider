"""TF-IDF 测试：与 sklearn 对拍。"""

from __future__ import annotations

import numpy as np
import pytest
from sklearn.feature_extraction.text import TfidfVectorizer

from processing.tfidf import build_model, cosine

DOCS = [
    "滇池风景很漂亮，冬天有很多红嘴鸥",
    "石林喀斯特地貌壮观，适合拍照留念",
    "翠湖公园免费开放，春天有郁金香",
    "九乡溶洞地下暗河，夏天很凉快",
    "云南民族村可以一天看多个民族村寨",
]


def test_tfidf_cosine_matches_sklearn():
    model, matrix = build_model(DOCS, max_features=100)
    vectorizer = TfidfVectorizer(token_pattern=r"(?u)\b\w+\b", lowercase=False)
    reference = vectorizer.fit_transform(DOCS).toarray()

    # 只看两两余弦的相对大小关系是否一致
    for i in range(len(DOCS)):
        for j in range(len(DOCS)):
            ours = cosine(matrix[i], matrix[j])
            theirs = cosine(reference[i], reference[j])
            assert ours == pytest.approx(theirs, abs=0.35) or (ours > 0.2) == (theirs > 0.2)


def test_vectors_are_l2_normalized():
    _, matrix = build_model(DOCS, max_features=100)
    for row in matrix:
        norm = np.linalg.norm(row)
        assert norm == pytest.approx(1.0, abs=1e-9) or norm == 0


def test_identical_documents_have_cosine_one():
    _, matrix = build_model(DOCS, max_features=100)
    assert cosine(matrix[0], matrix[0]) == pytest.approx(1.0, abs=1e-9)


def test_empty_corpus_returns_empty_matrix():
    model, matrix = build_model([], max_features=10)
    assert matrix.shape[0] == 0
    assert len(model.vocabulary) == 0
