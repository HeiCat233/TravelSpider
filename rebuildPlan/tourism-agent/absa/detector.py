# -*- coding: utf-8 -*-
"""
方面识别。

主路径：LLM 结构化抽取（一次调用同时给出 overall、方面、观点、极性、证据）
兜底  ：关键词规则（无 API key 或模型失败时使用，同时充当实验一的规则基线）

为什么主路径不用 NLI：中文 NLI 需要换模型，方面标签还得翻成英文 label 做蕴含推理，
错位风险高、实现成本不低；而 LLM 直接抽取在中文短评论上效果更好、代码更短。
NLI 在报告里作为对照方案讨论，不作为实现路径。
"""

from absa import prompts
from absa import rules as S
from contracts.enums import ASPECTS, PROMPT_VERSION, RULE_VERSION  # noqa: F401
from core import llm

SYSTEM = prompts.SYSTEM
ASPECT_DEFS = prompts.ASPECT_DEFS
USER_TMPL = prompts.USER_TMPL


def _clean(raw: dict) -> dict:
    """校验枚举，丢弃不合法的方面；证据不做改写，留给评估环节统计命中率。"""
    overall = raw.get("overall")
    if overall not in ("positive", "neutral", "negative"):
        overall = "neutral"

    aspects = []
    for a in raw.get("aspects") or []:
        if not isinstance(a, dict):
            continue
        name = str(a.get("aspect", "")).strip()
        if name not in ASPECTS:
            continue
        senti = a.get("sentiment")
        if senti not in ("positive", "neutral", "negative"):
            senti = "neutral"
        aspects.append({
            "aspect": name,
            "opinion": str(a.get("opinion", "")).strip()[:40],
            "sentiment": senti,
            "evidence": str(a.get("evidence", "")).strip()[:80],
        })
    return {"overall": overall, "aspects": aspects}


def detect_by_llm(text: str) -> dict:
    """主路径。失败时抛异常，由上层决定记 error 还是降级。"""
    raw = llm.chat_json(SYSTEM, USER_TMPL % (ASPECT_DEFS, text))
    return _clean(raw)


def detect_by_rules(text: str) -> dict:
    """规则兜底 / 实验一基线。"""
    items = []
    for sent in S.split_sentences(text):
        for aspect in S.aspects_in(sent):
            items.append({
                "aspect": aspect,
                "opinion": sent[:20],
                "sentiment": S.polarity_of(sent, "neutral"),
                "evidence": sent[:80],
            })
    return {"overall": S.overall_of(items), "aspects": items}


def detect(text: str, force_rules: bool = False) -> tuple[dict, str]:
    """
    返回 (结果字典, 实际使用的引擎名)。
    有 key 且未强制规则时走 LLM；失败一次后降级到规则，并把引擎名标出来。
    """
    if force_rules or not llm.is_live():
        return detect_by_rules(text), RULE_VERSION
    try:
        return detect_by_llm(text), llm.model_name()
    except Exception:
        return detect_by_rules(text), "rule-fallback"