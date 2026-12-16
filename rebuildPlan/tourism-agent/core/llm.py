# -*- coding: utf-8 -*-
"""
大模型调用出口。

原则：
  1. 全项目只有这一个地方创建 OpenAI 客户端，换模型只改 .env
  2. 有 key 走真实模型（主路径）；没有 key 由调用方降级到规则兜底，但会明确标记 model
  3. 统一记录 token 消耗，供实验五的成本评估直接取数

注意：这是全项目唯一的模块实例。`tourmind.llm` 只是把它挂到旧路径上（同一个对象），
所以无论从哪个入口拿到的 usage 都是同一份计数。
"""

import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv

# 先按项目根目录找 .env（不管从哪个目录启动都能读到），再退回默认查找
load_dotenv(Path(__file__).resolve().parent.parent / ".env")
load_dotenv()

_USAGE = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

_client = None


def api_key() -> str:
    return (os.getenv("LLM_API_KEY")
            or os.getenv("DASHSCOPE_API_KEY")
            or os.getenv("OPENAI_API_KEY")
            or "")


def is_live() -> bool:
    """是否配置了真实模型。"""
    return bool(api_key())


def model_name() -> str:
    return os.getenv("LLM_MODEL", "qwen-plus")


def base_url() -> str:
    return os.getenv("LLM_BASE_URL") or "https://dashscope.aliyuncs.com/compatible-mode/v1"


def client():
    global _client
    if _client is None:
        import httpx
        from openai import OpenAI
        # 直连：trust_env=False 绕开系统代理（Windows 注册表代理会中断 TLS 握手）
        _client = OpenAI(
            api_key=api_key(),
            base_url=base_url(),
            timeout=60,
            http_client=httpx.Client(trust_env=False),
        )
    return _client


def usage() -> dict:
    return dict(_USAGE)


def reset_usage() -> None:
    for k in _USAGE:
        _USAGE[k] = 0


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def extract_json(text: str) -> dict:
    """模型偶尔会包 markdown 代码块，这里兜一层。"""
    text = (text or "").strip()
    m = _FENCE.search(text)
    if m:
        text = m.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # 退一步：截取第一个 { 到最后一个 }
        i, j = text.find("{"), text.rfind("}")
        if i != -1 and j > i:
            return json.loads(text[i:j + 1])
        raise


def chat_json(system: str, user: str, *, retries: int = 2,
              temperature: float = 0.0,
              force_temperature: float | None = None) -> dict:
    """
    要求模型返回 JSON 对象并解析。
    失败重试 retries 次，仍失败抛异常 —— 由调用方决定是记 error 还是中止。
    force_temperature 显式指定时优先于环境变量 LLM_TEMPERATURE。
    """
    last = None
    if force_temperature is None:
        temperature = float(os.getenv("LLM_TEMPERATURE", temperature))
    else:
        temperature = float(force_temperature)
    for attempt in range(retries + 1):
        try:
            resp = client().chat.completions.create(
                model=model_name(),
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=temperature,
                response_format={"type": "json_object"},
            )
            _USAGE["calls"] += 1
            u = getattr(resp, "usage", None)
            if u:
                _USAGE["prompt_tokens"] += getattr(u, "prompt_tokens", 0) or 0
                _USAGE["completion_tokens"] += getattr(u, "completion_tokens", 0) or 0
                _USAGE["total_tokens"] += getattr(u, "total_tokens", 0) or 0
            return extract_json(resp.choices[0].message.content or "")
        except Exception as exc:      # 网络、限流、JSON 解析都走这里
            last = exc
    raise RuntimeError(f"模型调用失败（已重试 {retries} 次）：{last}")


def chat_text(system: str, user: str, *, temperature: float = 0.1) -> str:
    """不需要结构化输出时用这个，比如生成建议文案。"""
    temperature = float(os.getenv("LLM_TEMPERATURE", temperature))
    resp = client().chat.completions.create(
        model=model_name(),
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=temperature,
    )
    _USAGE["calls"] += 1
    u = getattr(resp, "usage", None)
    if u:
        _USAGE["prompt_tokens"] += getattr(u, "prompt_tokens", 0) or 0
        _USAGE["completion_tokens"] += getattr(u, "completion_tokens", 0) or 0
        _USAGE["total_tokens"] += getattr(u, "total_tokens", 0) or 0
    return resp.choices[0].message.content or ""
