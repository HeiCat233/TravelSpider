"""K-Means 测试：与 sklearn 对拍 + 边界。"""

from __future__ import annotations

import numpy as np
import pytest
from sklearn.cluster import KMeans

from processing.kmeans import kmeans, pca_2d


def _blobs(seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    centers = np.array([[0, 0], [8, 0], [0, 8], [8, 8]], dtype=float)
    points = [center + rng.normal(scale=0.35, size=(60, 2)) for center in centers]
    return np.vstack(points)


def test_inertia_close_to_sklearn():
    points = _blobs()
    _, _, inertia = kmeans(points, k=4, seed=11)
    reference = KMeans(n_clusters=4, n_init=10, random_state=11).fit(points)
    assert inertia == pytest.approx(reference.inertia_, rel=0.05)


def test_labels_count_matches_points():
    points = _blobs()
    labels, centers, _ = kmeans(points, k=4, seed=11)
    assert len(labels) == points.shape[0]
    assert centers.shape == (4, 2)
    assert len(set(labels.tolist())) == 4


def test_k_larger_than_points_is_clamped():
    points = np.array([[0.0, 0.0], [1.0, 1.0]])
    labels, centers, _ = kmeans(points, k=5, seed=1)
    assert centers.shape[0] <= 2
    assert len(labels) == 2


def test_pca_returns_two_dims():
    points = _blobs()
    projected = pca_2d(points)
    assert projected.shape == (points.shape[0], 2)


def test_empty_input_raises():
    with pytest.raises(ValueError):
        kmeans(np.zeros((0, 3)), k=3)
