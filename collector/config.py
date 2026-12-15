"""配置加载。所有模块通过这里读 yaml，避免到处拼路径。"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent


def project_root() -> Path:
    return ROOT


def resolve(path_like: str | os.PathLike[str]) -> Path:
    """把配置里的相对路径解析成项目根目录下的绝对路径。"""
    path = Path(path_like)
    return path if path.is_absolute() else ROOT / path


@lru_cache(maxsize=None)
def load_yaml(name: str) -> dict[str, Any]:
    path = ROOT / "config" / name
    if not path.exists():
        raise FileNotFoundError(f"缺少配置文件: {path}")
    with open(path, "r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError(f"配置文件 {path} 顶层必须是映射")
    return data


def settings() -> dict[str, Any]:
    return load_yaml("settings.yaml")


def sources() -> list[dict[str, Any]]:
    return list(load_yaml("sources.yaml").get("sources") or [])


def poi_alias() -> dict[str, Any]:
    return load_yaml("poi_alias.yaml")


def dataset_map() -> dict[str, Any]:
    return load_yaml("dataset_map.yaml")


def ensure_dir(path_like: str | os.PathLike[str]) -> Path:
    path = resolve(path_like)
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_path(key: str) -> Path:
    paths = settings().get("paths") or {}
    if key not in paths:
        raise KeyError(f"settings.yaml 的 paths 里没有 {key}")
    return resolve(paths[key])
