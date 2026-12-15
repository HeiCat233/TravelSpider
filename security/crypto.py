"""敏感字段加密：AES-256-GCM。

参数选择（答辩要能讲）：
- AES-256：对称加密，性能足够，Python cryptography 库有成熟实现；
- GCM 模式：AEAD，加密同时给出认证标签，密文被篡改会直接抛异常；
- 随机 12 字节 nonce：同一密钥下绝不重复，避免 GCM 的 nonce 重用风险；
- AAD = 字段名 + 行主键：把密文绑定到具体字段和记录，防止把 A 记录的密文
  挪到 B 记录上还能解密（密文搬运攻击）。

密钥来源：环境变量 KUNMING_SECRET_KEY（32 字节 base64）。
演示环境允许回落到固定密钥，但会在启动日志里警告。
"""

from __future__ import annotations

import base64
import hashlib
import os
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ENV_KEY = "KUNMING_SECRET_KEY"
DEV_FALLBACK = "kunming-course-project-demo-key-do-not-use-in-prod"
NONCE_SIZE = 12


def load_key() -> bytes:
    raw = os.environ.get(ENV_KEY, "")
    if raw:
        try:
            key = base64.b64decode(raw)
            if len(key) == 32:
                return key
        except Exception:
            pass
        # 不是合法 base64 时，按口令派生成 32 字节
        return hashlib.sha256(raw.encode("utf-8")).digest()
    return hashlib.sha256(DEV_FALLBACK.encode("utf-8")).digest()


def is_dev_key() -> bool:
    return not os.environ.get(ENV_KEY)


@dataclass
class Cipher:
    key: bytes

    @classmethod
    def default(cls) -> "Cipher":
        return cls(load_key())

    def encrypt(self, plaintext: str, aad: str = "") -> str:
        """返回 base64(nonce || ciphertext || tag)。"""
        if plaintext is None:
            plaintext = ""
        nonce = os.urandom(NONCE_SIZE)
        aes = AESGCM(self.key)
        blob = aes.encrypt(nonce, str(plaintext).encode("utf-8"), aad.encode("utf-8"))
        return base64.b64encode(nonce + blob).decode("ascii")

    def decrypt(self, token: str, aad: str = "") -> str:
        if not token:
            return ""
        raw = base64.b64decode(token)
        nonce, blob = raw[:NONCE_SIZE], raw[NONCE_SIZE:]
        aes = AESGCM(self.key)
        return aes.decrypt(nonce, blob, aad.encode("utf-8")).decode("utf-8")


def mask_name(name: str) -> str:
    """姓名脱敏：保留首字，其余用 * 代替。"""
    value = (name or "").strip()
    if not value:
        return ""
    if len(value) == 1:
        return value + "*"
    return value[0] + "*" * (len(value) - 1)


def mask_location(location: str) -> str:
    """归属地脱敏：只保留省级。"""
    value = (location or "").strip()
    for suffix in ("省", "市", "自治区", "特别行政区"):
        idx = value.find(suffix)
        if idx > 0:
            return value[: idx + len(suffix)]
    return value[:3] if len(value) > 3 else value


def mask_id(value: str) -> str:
    """标识符脱敏：保留前 4 后 2。"""
    text = str(value or "")
    if len(text) <= 6:
        return "*" * len(text)
    return f"{text[:4]}{'*' * (len(text) - 6)}{text[-2:]}"
