"""接口测试：未授权 401、越权 403、加密接口可用。"""

from __future__ import annotations

import pytest

from security.demo import app as demo_app
from security.demo.app import create_app


@pytest.fixture
def client():
    # 每个用例重置限流状态，避免前一个用例把桶打空
    demo_app.LOGIN_LIMITER.reset()
    demo_app.API_LIMITER.reset()
    app = create_app()
    app.config.update(TESTING=True)
    with app.test_client() as test_client:
        yield test_client


def test_user_endpoint_requires_token(client):
    resp = client.get("/api/user")
    assert resp.status_code == 401


def test_admin_endpoint_rejects_viewer(client):
    login = client.post("/api/login", json={"username": "viewer", "password": "Viewer@2026"})
    assert login.status_code == 200
    token = login.get_json()["token"]

    resp = client.get("/api/admin/users", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403


def test_admin_endpoint_allows_admin(client):
    login = client.post("/api/login", json={"username": "admin", "password": "Admin@2026"})
    token = login.get_json()["token"]
    resp = client.get("/api/admin/users", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.get_json()["ok"] is True


def test_login_rejects_wrong_password(client):
    resp = client.post("/api/login", json={"username": "admin", "password": "wrong"})
    assert resp.status_code == 401


def test_encrypt_decrypt_endpoints(client):
    enc = client.post("/api/crypto/encrypt", json={"text": "张小明"})
    assert enc.status_code == 200
    cipher = enc.get_json()["cipher"]

    dec = client.post("/api/crypto/decrypt", json={"cipher": cipher})
    assert dec.status_code == 200
    assert dec.get_json()["text"] == "张小明"


def test_tampered_cipher_rejected(client):
    enc = client.post("/api/crypto/encrypt", json={"text": "张小明"})
    cipher = enc.get_json()["cipher"]
    tampered = cipher[:-4] + ("AAAA" if not cipher.endswith("AAAA") else "BBBB")
    resp = client.post("/api/crypto/decrypt", json={"cipher": tampered})
    assert resp.status_code == 400


def test_security_headers_present(client):
    resp = client.get("/api/health")
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert "max-age" in resp.headers["Strict-Transport-Security"]
    assert "default-src 'self'" in resp.headers["Content-Security-Policy"]


def test_login_cookie_is_hardened(client):
    resp = client.post("/api/login", json={"username": "viewer", "password": "Viewer@2026"})
    cookie = resp.headers["Set-Cookie"]
    assert "HttpOnly" in cookie
    assert "Secure" in cookie
    assert "SameSite=Lax" in cookie


def test_cookie_alone_authenticates(client):
    """不带 Authorization 头，仅凭登录写入的 Cookie 也要能通过鉴权。"""
    client.post("/api/login", json={"username": "admin", "password": "Admin@2026"})
    assert client.get("/api/user").status_code == 200


def test_login_rate_limited(client):
    for _ in range(6):
        client.post("/api/login", json={"username": "viewer", "password": "wrong"})
    resp = client.post("/api/login", json={"username": "viewer", "password": "wrong"})
    assert resp.status_code == 429
    assert "Retry-After" in resp.headers
