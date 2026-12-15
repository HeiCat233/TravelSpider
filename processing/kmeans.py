"""手写 K-Means（k-means++ 初始化 + Lloyd 迭代）。

为什么手写：K-Means 本身只有两个步骤，比调包更能讲清「算法自己实现」。
sklearn 只在单测里做对拍，不进入主流程。

k-means++ 初始化：
1. 随机取一个样本做第一个中心；
2. 计算每个样本到最近中心的距离平方 D(x)；
3. 以正比于 D(x) 的概率抽下一个中心；
4. 重复直到 k 个中心。

Lloyd 迭代：
1. 分配：每个点归到最近中心；
2. 更新：中心 = 所属点的均值；
3. 中心移动距离 < tol 或达到 max_iter 则停。
"""

from __future__ import annotations

import numpy as np


def _sq_distances(points: np.ndarray, centers: np.ndarray) -> np.ndarray:
    """返回 (n_samples, k) 的平方欧氏距离矩阵。"""
    # ||x - c||^2 = ||x||^2 - 2x·c + ||c||^2
    x2 = np.sum(points**2, axis=1, keepdims=True)
    c2 = np.sum(centers**2, axis=1, keepdims=True).T
    return np.maximum(x2 - 2 * points @ centers.T + c2, 0.0)


def kmeans_plusplus(points: np.ndarray, k: int, rng: np.random.Generator) -> np.ndarray:
    n = points.shape[0]
    centers = [points[rng.integers(n)]]
    for _ in range(1, k):
        dist = _sq_distances(points, np.array(centers)).min(axis=1)
        total = dist.sum()
        if total <= 0:
            # 所有点重合，随机补齐
            centers.append(points[rng.integers(n)])
            continue
        probs = dist / total
        index = int(rng.choice(n, p=probs))
        centers.append(points[index])
    return np.array(centers)


def kmeans(
    points: np.ndarray,
    k: int = 5,
    max_iter: int = 200,
    tol: float = 1e-4,
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray, float]:
    """返回 (labels, centers, inertia)。"""
    if points.shape[0] == 0:
        raise ValueError("空输入")
    k = min(k, points.shape[0])
    rng = np.random.default_rng(seed)
    centers = kmeans_plusplus(points, k, rng)
    labels = np.zeros(points.shape[0], dtype=np.int32)
    inertia = 0.0

    for _ in range(max_iter):
        dist = _sq_distances(points, centers)
        labels = np.argmin(dist, axis=1)
        inertia = float(dist[np.arange(points.shape[0]), labels].sum())

        new_centers = centers.copy()
        for cluster in range(k):
            members = points[labels == cluster]
            if members.shape[0] > 0:
                new_centers[cluster] = members.mean(axis=0)

        shift = float(np.linalg.norm(new_centers - centers))
        centers = new_centers
        if shift < tol:
            break

    dist = _sq_distances(points, centers)
    labels = np.argmin(dist, axis=1)
    inertia = float(dist[np.arange(points.shape[0]), labels].sum())
    return labels, centers, inertia


def pca_2d(points: np.ndarray) -> np.ndarray:
    """手写 PCA 降到 2 维，用于聚类散点图。"""
    if points.shape[0] == 0:
        return np.zeros((0, 2))
    centered = points - points.mean(axis=0, keepdims=True)
    # 协方差矩阵的特征分解
    cov = np.cov(centered, rowvar=False)
    eigvals, eigvecs = np.linalg.eigh(cov)
    order = np.argsort(-eigvals)[:2]
    basis = eigvecs[:, order]
    return centered @ basis
