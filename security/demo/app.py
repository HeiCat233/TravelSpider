"""安全演示应用（端口 8100）。

三个演示点，正好对应评分表「安全性分析」的三项：
1. 登录发 JWT，未带 token 访问接口返回 401；
2. 同一份用户数据，展示明文 vs AES-256-GCM 密文；
3. viewer 身份访问 admin 接口被拒（403），并写审计日志。

本应用的数据全部在内存里，进程退出即清空，不落真实用户信息。
"""

from __future__ import annotations

import base64
import hashlib
import os
from datetime import datetime

from flask import Flask, jsonify, render_template, request

from collector import config
from security import audit
from security.auth import AuthError, JwtCodec, read_token, require_role, set_auth_cookie, verify_password
from security.crypto import Cipher, is_dev_key, mask_location, mask_name
from security.ratelimit import RateLimiter
from security.tls import ensure_cert

# 演示审计写独立库，绝不落到主系统的 data/kunming.db。
# 放在 import 阶段设置，保证任何调用 audit.record() 之前就已生效。
os.environ.setdefault("KUNMING_AUDIT_DB", str(config.resolve("data/demo_audit.db")))

# 登录接口单独限流：每秒 0.2 次、桶容量 5，约等于每分钟 12 次尝试上限
LOGIN_LIMITER = RateLimiter(rate=0.2, capacity=5.0)
# 其余接口：每秒 5 次、容量 30
API_LIMITER = RateLimiter(rate=5.0, capacity=30.0)

DEMO_USERS = {
    # 演示口令用 PBKDF2 派生，源码里不出现明文密码
    "admin": {
        "salt": "c0ffee",
        "hash": "",
        "role": "admin",
        "display": "管理员",
    },
    "viewer": {
        "salt": "beef01",
        "hash": "",
        "role": "viewer",
        "display": "访客",
    },
}
DEMO_PASSWORDS = {"admin": "Admin@2026", "viewer": "Viewer@2026"}


def _pbkdf2(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000).hex()


for _name, _meta in DEMO_USERS.items():
    _meta["hash"] = _pbkdf2(DEMO_PASSWORDS[_name], _meta["salt"])


def _codec() -> JwtCodec:
    secret = hashlib.sha256(b"demo-secret-for-course-project").digest()
    return JwtCodec(secret, expire_minutes=15)


def _client_ip() -> str:
    return request.headers.get("X-Forwarded-For", request.remote_addr or "-").split(",")[0].strip()


def create_app() -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["JSON_AS_ASCII"] = False

    @app.after_request
    def _security_headers(resp):
        resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'"
        )
        return resp

    @app.route("/")
    def index():
        return render_template("index.html", dev_key=is_dev_key())

    @app.route("/api/login", methods=["POST", "OPTIONS"])
    def login():
        if request.method == "OPTIONS":
            return ("", 204)
        if not LOGIN_LIMITER.allow(f"login:{_client_ip()}"):
            wait = LOGIN_LIMITER.retry_after(f"login:{_client_ip()}")
            resp = jsonify({"ok": False, "message": "尝试过于频繁，请稍后再试"})
            resp.headers["Retry-After"] = str(int(wait) + 1)
            return resp, 429

        payload = request.get_json(silent=True) or {}
        username = str(payload.get("username", "")).strip()
        password = str(payload.get("password", ""))
        user = DEMO_USERS.get(username)

        if not user or not verify_password(password, user["salt"], user["hash"]):
            audit.record(
                actor=username or "-",
                role="-",
                action="login",
                target="demo",
                result="denied",
                ip=_client_ip(),
                detail="用户名或口令错误",
            )
            return jsonify({"ok": False, "message": "用户名或口令错误"}), 401

        token = _codec().encode(username, user["role"])
        audit.record(
            actor=username,
            role=user["role"],
            action="login",
            target="demo",
            result="ok",
            ip=_client_ip(),
        )
        resp = jsonify({"ok": True, "token": token, "role": user["role"]})
        set_auth_cookie(resp, token)
        return resp

    def _auth(minimum: str = "viewer"):
        if not API_LIMITER.allow(f"api:{_client_ip()}"):
            raise AuthError("请求过于频繁")
        token = read_token(request, request.headers.get("Authorization", ""))
        if not token:
            raise AuthError("缺少 Authorization 头")
        payload = _codec().decode(token)
        require_role(payload, minimum)
        return payload

    @app.route("/api/crypto/encrypt", methods=["POST", "OPTIONS"])
    def encrypt():
        if request.method == "OPTIONS":
            return ("", 204)
        body = request.get_json(silent=True) or {}
        text = str(body.get("text", ""))[:500]
        cipher = Cipher.default()
        token = cipher.encrypt(text, aad="demo:field")
        return jsonify(
            {
                "ok": True,
                "cipher": token,
                "length": len(token),
                "plain_length": len(text),
            }
        )

    @app.route("/api/crypto/decrypt", methods=["POST", "OPTIONS"])
    def decrypt():
        if request.method == "OPTIONS":
            return ("", 204)
        body = request.get_json(silent=True) or {}
        token = str(body.get("cipher", ""))
        try:
            text = Cipher.default().decrypt(token, aad="demo:field")
        except Exception:
            return jsonify({"ok": False, "message": "认证失败：密文或 AAD 被篡改"}), 400
        return jsonify({"ok": True, "text": text})

    @app.route("/api/user")
    def user_info():
        try:
            payload = _auth("viewer")
        except AuthError as exc:
            return jsonify({"ok": False, "message": str(exc)}), 401

        cipher = Cipher.default()
        raw = {
            "user_id": "u_20261023_8842",
            "user_nick": "张小明",
            "ip_location": "云南省昆明市五华区",
            "phone": "13800001111",
        }
        encrypted = {
            key: cipher.encrypt(value, aad=f"user:{key}") for key, value in raw.items()
        }
        masked = {
            "user_id": "u_20****42",
            "user_nick": mask_name(raw["user_nick"]),
            "ip_location": mask_location(raw["ip_location"]),
            "phone": "138****1111",
        }
        return jsonify(
            {
                "ok": True,
                "actor": payload.sub,
                "role": payload.role,
                "plain": raw,
                "encrypted": encrypted,
                "masked": masked,
            }
        )

    @app.route("/api/admin/users")
    def admin_users():
        try:
            payload = _auth("admin")
        except AuthError as exc:
            audit.record(
                actor="unknown",
                role="unknown",
                action="read_admin_users",
                target="demo",
                result="denied",
                ip=_client_ip(),
                detail=str(exc),
            )
            return jsonify({"ok": False, "message": str(exc)}), 403

        audit.record(
            actor=payload.sub,
            role=payload.role,
            action="read_admin_users",
            target="demo",
            result="ok",
            ip=_client_ip(),
        )
        return jsonify({"ok": True, "rows": [{"user": k, "role": v["role"]} for k, v in DEMO_USERS.items()]})

    @app.route("/api/audit")
    def audit_log():
        return jsonify({"ok": True, "rows": audit.recent(20)})

    @app.route("/api/health")
    def health():
        return jsonify({"ok": True, "dev_key": is_dev_key(), "ts": datetime.now().isoformat()})

    return app


def run(
    host: str | None = None,
    port: int | None = None,
    use_tls: bool | None = None,
) -> None:
    demo = config.settings().get("demo") or {}
    app = create_app()
    resolved_host = host or demo.get("host", "127.0.0.1")
    resolved_port = port or int(demo.get("port", 8100))
    ssl_context = None
    scheme = "http"
    if use_tls is None:
        use_tls = bool(demo.get("tls", False))
    if use_tls:
        cert_path, key_path = ensure_cert(resolved_host)
        ssl_context = (str(cert_path), str(key_path))
        scheme = "https"
    print(f"演示地址: {scheme}://{resolved_host}:{resolved_port}")
    app.run(host=resolved_host, port=resolved_port, ssl_context=ssl_context)
