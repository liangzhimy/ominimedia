"""Milestone 1 Tests: AES-256-GCM vault, JWT/API-Key/MCP/WS auth, multi-tenant isolation, signed URLs, scheduler."""
from __future__ import annotations

import hashlib
import time
import pytest
from starlette.testclient import TestClient

from backend.app.core.security import (
    create_access_token,
    decrypt_secret,
    encrypt_secret,
    hash_password,
)
from backend.app.core.storage import create_signed_token, get_storage, verify_signed_token
from backend.app.database import get_session_factory
from backend.app.models import Account, Source, User, Workspace
from backend.app.services.background_runner import background_runner


@pytest.mark.asyncio
async def test_aes256_gcm_and_settings_secret_masking(client):
    raw = "sk-super-secret-omni-key-987654321"
    enc = encrypt_secret(raw)
    assert enc.startswith("enc:v1:")
    assert raw not in enc
    assert decrypt_secret(enc) == raw

    # Save via settings API and verify plaintext is never echoed back
    r = await client.put(
        "/api/settings",
        json={
            "items": [
                {"key": "llm_api_key", "value": raw, "category": "llm", "is_secret": True},
                {"key": "llm_fast_model", "value": "gpt-4o-mini", "category": "llm", "is_secret": False},
            ]
        },
    )
    assert r.status_code == 200
    g = await client.get("/api/settings")
    assert g.status_code == 200
    by_key = {item["key"]: item for item in g.json()["items"]}
    assert by_key["llm_api_key"]["has_value"] is True
    assert raw not in by_key["llm_api_key"]["display_value"]
    assert "••••" in by_key["llm_api_key"]["display_value"]

    # Reset llm_api_key back to empty so subsequent tests stay in deterministic offline mode
    await client.put(
        "/api/settings",
        json={"items": [{"key": "llm_api_key", "value": "", "category": "llm", "is_secret": True}]},
    )


@pytest.mark.asyncio
async def test_jwt_apikey_mcp_auth_and_multitenant_isolation(client, api_key):
    # 1. Force auth rejection when unauthenticated
    r_unauth = await client.get("/api/auth/me", headers={"X-Force-Auth": "1"})
    assert r_unauth.status_code == 401

    # 2. Login via username/password -> JWT
    r_login = await client.post("/api/auth/login", json={"username": "admin", "password": "omni-admin-v2"})
    assert r_login.status_code == 200
    jwt_token = r_login.json()["access_token"]

    r_me = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {jwt_token}", "X-Force-Auth": "1"})
    assert r_me.status_code == 200
    ws_a = r_me.json()["workspace_id"]

    # 3. MCP MUST reject unauthenticated requests even in dev mode
    r_mcp_unauth = await client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r_mcp_unauth.status_code == 401

    r_mcp_ok = await client.post(
        "/mcp",
        headers={"X-API-Key": api_key},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert r_mcp_ok.status_code == 200
    assert len(r_mcp_ok.json()["result"]["tools"]) >= 5

    # 4. Multi-tenant isolation: create Tenant B and verify zero cross-tenant visibility
    factory = get_session_factory()
    async with factory() as db:
        ws_b = Workspace(name="Tenant B Studio", slug="tenant-b-iso")
        db.add(ws_b)
        await db.flush()
        user_b = User(
            workspace_id=ws_b.id,
            username="tenant_b_owner",
            password_hash=hash_password("pass-b-123"),
            role="admin",
        )
        db.add(user_b)
        await db.flush()
        token_b = create_access_token(user_b.id, ws_b.id, user_b.role)
        await db.commit()

    src_a = await client.get("/api/sources", headers={"Authorization": f"Bearer {jwt_token}", "X-Force-Auth": "1"})
    assert len(src_a.json()) >= 10
    first_src_a_id = src_a.json()[0]["id"]

    src_b = await client.get("/api/sources", headers={"Authorization": f"Bearer {token_b}", "X-Force-Auth": "1"})
    assert src_b.status_code == 200
    assert len(src_b.json()) == 0

    # Tenant B cannot delete or mutate Tenant A's source
    r_cross = await client.delete(
        f"/api/sources/{first_src_a_id}",
        headers={"Authorization": f"Bearer {token_b}", "X-Force-Auth": "1"},
    )
    assert r_cross.status_code == 404
    assert ws_a != ws_b.id


@pytest.mark.asyncio
async def test_signed_media_url_and_expiry(client):
    storage = get_storage()
    payload = b"OmniMedia Studio v2.0 Cross-Network Signed Asset Payload"
    stored = storage.put_bytes("test/signed_demo.bin", payload, content_type="application/octet-stream")
    expected_sha = hashlib.sha256(payload).hexdigest()
    assert stored.sha256 == expected_sha

    token = stored.signed_url.split("/api/media/signed/")[-1]
    r_dl = await client.get(f"/api/media/signed/{token}")
    assert r_dl.status_code == 200
    assert r_dl.content == payload
    assert r_dl.headers.get("X-Omni-SHA256") == expected_sha

    # Tampered token rejected
    r_bad = await client.get(f"/api/media/signed/{token}tampered")
    assert r_bad.status_code == 403

    # Expired token rejected
    expired_tok = create_signed_token("test/signed_demo.bin", ttl_seconds=-5)
    assert verify_signed_token(expired_tok) is None
    r_exp = await client.get(f"/api/media/signed/{expired_tok}")
    assert r_exp.status_code == 403


def test_executor_ws_rejects_invalid_pairing_token(test_env):
    with TestClient(test_env["app"]) as tc:
        with pytest.raises(Exception):
            with tc.websocket_connect("/ws/executor?pairing_token=invalid_token_xyz"):
                pass


@pytest.mark.asyncio
async def test_background_runner_daily_reset_and_patrol(client):
    factory = get_session_factory()
    async with factory() as db:
        from sqlalchemy import select

        acc = (await db.execute(select(Account).limit(1))).scalar_one()
        acc.published_today = 7
        await db.commit()

    reset_cnt = await background_runner.tick_daily_reset()
    assert reset_cnt >= 1

    async with factory() as db:
        from sqlalchemy import select

        acc = (await db.execute(select(Account).limit(1))).scalar_one()
        assert acc.published_today == 0

    patrolled = await background_runner.tick_patrol_sessions()
    assert patrolled >= 1
