"""加密与鉴权测试。"""

from __future__ import annotations

import base64
import os

import pytest

from security.auth import AuthError, JwtCodec, require_role
from security.crypto import Cipher, mask_id, mask_location, mask_name


@pytest.fixture
def cipher() -> Cipher:
    return Cipher(os.urandom(32))


def test_encrypt_decrypt_roundtrip(cipher):
    text = "张小明 / 云南省昆明市五华区 / 13800001111"
    token = cipher.encrypt(text, aad="user:nick")
    assert token != text
    assert cipher.decrypt(token, aad="user:nick") == text


def test_ciphertext_differs_each_time(cipher):
    text = "同一段明文"
    assert cipher.encrypt(text) != cipher.encrypt(text)


def test_tampered_ciphertext_rejected(cipher):
    token = cipher.encrypt("敏感内容", aad="f")
    raw = bytearray(base64.b64decode(token))
    raw[-1] ^= 0x01
    with pytest.raises(Exception):
        cipher.decrypt(base64.b64encode(bytes(raw)).decode(), aad="f")


def test_wrong_aad_rejected(cipher):
    token = cipher.encrypt("敏感内容", aad="field_a")
    with pytest.raises(Exception):
        cipher.decrypt(token, aad="field_b")


def test_empty_token_returns_empty(cipher):
    assert cipher.decrypt("") == ""


def test_masking_helpers():
    assert mask_name("张小明") == "张**"
    assert mask_name("李") == "李*"
    assert mask_location("云南省昆明市五华区") == "云南省"
    assert mask_id("u_20261023_8842").startswith("u_20")
    assert "*" in mask_id("u_20261023_8842")


def test_jwt_roundtrip():
    codec = JwtCodec(b"k" * 32, expire_minutes=15)
    token = codec.encode("admin", "admin", now=1_700_000_000)
    payload = codec.decode(token, now=1_700_000_100)
    assert payload.sub == "admin"
    assert payload.role == "admin"


def test_jwt_expired():
    codec = JwtCodec(b"k" * 32, expire_minutes=15)
    token = codec.encode("viewer", "viewer", now=1_700_000_000)
    with pytest.raises(AuthError):
        codec.decode(token, now=1_700_000_000 + 16 * 60)


def test_jwt_tampered_signature():
    codec = JwtCodec(b"k" * 32)
    token = codec.encode("viewer", "viewer")
    parts = token.split(".")
    parts[1] = parts[1][:-2] + ("AA" if not parts[1].endswith("AA") else "BB")
    with pytest.raises(AuthError):
        codec.decode(".".join(parts))


def test_require_role_blocks_viewer():
    codec = JwtCodec(b"k" * 32)
    payload = codec.decode(codec.encode("viewer", "viewer"))
    with pytest.raises(AuthError):
        require_role(payload, "admin")
    require_role(payload, "viewer")
