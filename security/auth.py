"""JWT 鉴权：HS256，双角色，15 分钟过期。

不依赖 PyJWT，手写最小实现（HS256 = HMAC-SHA256 + base64url），
好处是答辩时能逐行讲清楚 token 由哪三段组成、签名怎么校验。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Any


class AuthError(Exception):
    """鉴权失败。"""


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64d(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


@dataclass
class TokenPayload:
    sub: str
    role: str
    exp: int
    iat: int

    def to_dict(self) -> dict[str, Any]:
        return {"sub": self.sub, "role": self.role, "exp": self.exp, "iat": self.iat}


class JwtCodec:
    def __init__(self, secret: bytes, algorithm: str = "HS256", expire_minutes: int = 15) -> None:
        if algorithm != "HS256":
            raise ValueError("只支持 HS256")
        self.secret = secret
        self.algorithm = algorithm
        self.expire_seconds = expire_minutes * 60

    def encode(self, subject: str, role: str, now: int | None = None) -> str:
        issued = now if now is not None else int(time.time())
        header = {"alg": self.algorithm, "typ": "JWT"}
        payload = TokenPayload(
            sub=subject, role=role, iat=issued, exp=issued + self.expire_seconds
        ).to_dict()
        segments = [
            _b64e(json.dumps(header, separators=(",", ":")).encode("utf-8")),
            _b64e(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")),
        ]
        signing_input = ".".join(segments).encode("ascii")
        signature = hmac.new(self.secret, signing_input, hashlib.sha256).digest()
        segments.append(_b64e(signature))
        return ".".join(segments)

    def decode(self, token: str, now: int | None = None) -> TokenPayload:
        try:
            header_b64, payload_b64, signature_b64 = token.split(".")
        except ValueError as exc:
            raise AuthError("token 格式错误") from exc

        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected = hmac.new(self.secret, signing_input, hashlib.sha256).digest()
        actual = _b64d(signature_b64)
        if not hmac.compare_digest(expected, actual):
            raise AuthError("签名校验失败")

        header = json.loads(_b64d(header_b64))
        if header.get("alg") != self.algorithm:
            raise AuthError("算法不匹配")

        payload = json.loads(_b64d(payload_b64))
        current = now if now is not None else int(time.time())
        if int(payload.get("exp", 0)) < current:
            raise AuthError("token 已过期")
        return TokenPayload(
            sub=str(payload.get("sub", "")),
            role=str(payload.get("role", "viewer")),
            exp=int(payload.get("exp", 0)),
            iat=int(payload.get("iat", 0)),
        )


ROLE_RANK = {"viewer": 1, "admin": 2}


def require_role(payload: TokenPayload, minimum: str) -> None:
    if ROLE_RANK.get(payload.role, 0) < ROLE_RANK.get(minimum, 99):
        raise AuthError(f"权限不足：需要 {minimum}")


def verify_password(password: str, salt: str, expected_hash: str) -> bool:
    """PBKDF2 派生后做常量时间比较。

    用 `!=` 比较会在第一个不同字节处提前返回，攻击者可借响应时间逐字节
    猜测哈希；compare_digest 的耗时与内容无关，消除这个侧信道。
    """
    actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000).hex()
    return hmac.compare_digest(actual, expected_hash)


COOKIE_NAME = "kunming_token"


def set_auth_cookie(response, token: str, max_age: int = 900) -> None:
    """把 JWT 写进加固过的 Cookie。

    Secure  : 只在 HTTPS 下发送，防明文链路泄露
    HttpOnly: 脚本读不到，降低 XSS 窃取 token 的危害
    SameSite: Lax，跨站 POST 不带 Cookie，缓解 CSRF
    """
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=max_age,
        secure=True,
        httponly=True,
        samesite="Lax",
        path="/",
    )


def read_token(request, header_value: str = "") -> str:
    """优先取 Authorization 头，其次取 Cookie。"""
    if header_value.startswith("Bearer "):
        return header_value[7:]
    return request.cookies.get(COOKIE_NAME, "")
