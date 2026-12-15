# -*- coding: utf-8 -*-
"""
配置单出口。

原则：项目里所有"可调的数"都从这个文件出，别处不许再写魔法数字。
读取顺序：环境变量 > .env > 这里的默认值。

用法：
    from config.settings import settings
    settings.sample_per_query      # 8
    settings.data_dir / "kunming_reviews.csv"
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent

# .env 固定在项目根，不管从哪个目录启动都能读到
load_dotenv(ROOT / ".env")
load_dotenv()


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "") or default)
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, "") or default)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    # ---------------- 路径
    root: Path = ROOT
    data_dir: Path = ROOT / "data"
    cache_dir: Path = ROOT / "cache"
    results_dir: Path = ROOT / "results"
    docs_dir: Path = ROOT / "docs"

    # ---------------- 模型
    api_key: str = field(default_factory=lambda: (
        os.getenv("LLM_API_KEY") or os.getenv("DASHSCOPE_API_KEY")
        or os.getenv("OPENAI_API_KEY") or ""))
    model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "qwen-plus"))
    base_url: str = field(default_factory=lambda: (
        os.getenv("LLM_BASE_URL") or "https://dashscope.aliyuncs.com/compatible-mode/v1"))
    temperature: float = field(default_factory=lambda: _float("LLM_TEMPERATURE", 0.0))
    timeout: int = field(default_factory=lambda: _int("LLM_TIMEOUT", 60))

    # ---------------- 业务参数
    sample_per_query: int = field(default_factory=lambda: _int("SAMPLE_PER_QUERY", 8))
    trend_recent_months: int = field(default_factory=lambda: _int("TREND_RECENT_MONTHS", 3))
    trend_alert_pct: float = field(default_factory=lambda: _float("TREND_ALERT_PCT", 50.0))
    trend_alert_min_neg: int = field(default_factory=lambda: _int("TREND_ALERT_MIN_NEG", 10))
    issue_top_k: int = field(default_factory=lambda: _int("ISSUE_TOP_K", 6))

    # ---------------- 评测与实验
    eval_sample_size: int = field(default_factory=lambda: _int("EVAL_SAMPLE_SIZE", 300))
    eval_seed: int = field(default_factory=lambda: _int("EVAL_SEED", 20261207))
    probe_size: int = field(default_factory=lambda: _int("PROBE_SIZE", 200))
    absa_concurrency: int = field(default_factory=lambda: _int("ABSA_CONCURRENCY", 4))

    # ---------------- 契约版本
    event_protocol: str = "v1"
    rule_version: str = "rule-v2"
    prompt_version: str = "v1"

    @property
    def is_live(self) -> bool:
        return bool(self.api_key)


settings = Settings()