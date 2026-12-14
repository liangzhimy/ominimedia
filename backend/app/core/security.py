"""Production security: AES-256-GCM vault, password hashing, JWT, API keys, pairing tokens, RBAC."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..database import get_db
from ..models import ApiKey, ExecutorNode, User, utcnow


# --- AES-256-GCM Credential & Setting Vault ---

def encrypt_secret(plaintext: str) -> str:
    """Encrypt sensitive payloads with AES-256-GCM; never persists plaintext."""
    if not plaintext:
        return ""
    key = get_settings().resolved_aes_key()
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), None)
    return "enc:v1:" + base64.urlsafe_b64encode(nonce + ct).decode("ascii")


def decrypt_secret(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    if not ciphertext.startswith("enc:v1:"):
        return ciphertext
    raw = base64.urlsafe_b64decode(ciphertext[len("enc:v1:"):].encode("ascii"))
    nonce, ct = raw[:12], raw[12:]
    key = get_settings().resolved_aes_key()
    return AESGCM(key).decrypt(nonce, ct, None).decode("utf-8")


def encrypt_json_secret(data: dict[str, Any]) -> str:
    return encrypt_secret(json.dumps(data, ensure_ascii=False))


def decrypt_json_secret(ciphertext: str) -> dict[str, Any]:
    if not ciphertext:
        return {}
    try:
        return json.loads(decrypt_secret(ciphertext))
    except Exception:
        return {}


def mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "••••••••"
    return f"{value[:4]}••••{value[-4:]}"


# --- Password Hashing (PBKDF2-HMAC-SHA256) ---

def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return f"pbkdf2_sha256$200000${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_b64, hash_b64 = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(hash_b64)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iters))
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


# --- Token & Hash Utilities ---

def sha256_hex(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    """Return (plaintext_key, prefix, sha256_hash)."""
    token = f"omni_live_{secrets.token_urlsafe(30)}"
    return token, token[:16], sha256_hex(token)


def generate_pairing_token() -> tuple[str, str, str]:
    """Return (plaintext_token, prefix, sha256_hash) for executor node WS auth."""
    token = f"omni_pair_{secrets.token_urlsafe(24)}"
    return token, token[:16], sha256_hex(token)


def create_access_token(user_id: str, workspace_id: str, role: str) -> str:
    settings = get_settings()
    exp = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {
        "sub": user_id,
        "ws": workspace_id,
        "role": role,
        "exp": exp,
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, settings.resolved_secret_key(), algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    return jwt.decode(token, settings.resolved_secret_key(), algorithms=[settings.jwt_algorithm])


# --- Auth Principal & Dependencies ---

@dataclass
class AuthContext:
    user_id: str
    username: str
    workspace_id: str
    role: str
    auth_method: str  # jwt | api_key | dev_auto
    scopes: list[str]


async def _resolve_api_key(db: AsyncSession, raw_key: str) -> AuthContext | None:
    key_hash = sha256_hex(raw_key.strip())
    res = await db.execute(
        select(ApiKey, User)
        .join(User, User.id == ApiKey.user_id)
        .where(ApiKey.key_hash == key_hash, ApiKey.is_active.is_(True), User.is_active.is_(True))
    )
    row = res.first()
    if not row:
        return None
    api_key, user = row
    if api_key.expires_at:
        exp = api_key.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < utcnow():
            return None
    api_key.last_used_at = utcnow()
    return AuthContext(
        user_id=user.id,
        username=user.username,
        workspace_id=api_key.workspace_id,
        role=user.role,
        auth_method="api_key",
        scopes=list(api_key.scopes or ["read", "write", "mcp"]),
    )


async def _resolve_jwt(db: AsyncSession, token: str) -> AuthContext | None:
    try:
        payload = decode_access_token(token)
    except jwt.PyJWTError:
        return None
    user_id = payload.get("sub")
    ws_id = payload.get("ws")
    res = await db.execute(select(User).where(User.id == user_id, User.workspace_id == ws_id, User.is_active.is_(True)))
    user = res.scalar_one_or_none()
    if not user:
        return None
    return AuthContext(
        user_id=user.id,
        username=user.username,
        workspace_id=user.workspace_id,
        role=user.role,
        auth_method="jwt",
        scopes=["read", "write", "mcp", "publish", "admin"],
    )


async def get_current_auth(
    request: Request,
    db: AsyncSession = Depends(get_db),
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    omni_session: str | None = Cookie(default=None),
) -> AuthContext:
    # 1. X-API-Key header
    if x_api_key:
        ctx = await _resolve_api_key(db, x_api_key)
        if ctx:
            return ctx
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired X-API-Key")

    # 2. Authorization: Bearer <jwt or api_key>
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        if token.startswith("omni_live_"):
            ctx = await _resolve_api_key(db, token)
        else:
            ctx = await _resolve_jwt(db, token)
        if ctx:
            return ctx
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired Bearer token")

    # 3. HttpOnly JWT Cookie
    if omni_session:
        ctx = await _resolve_jwt(db, omni_session)
        if ctx:
            return ctx

    # 4. Dev auto-login fallback (strictly disabled in production or when OMNI_DEV_AUTO_LOGIN=false)
    settings = get_settings()
    if settings.dev_auto_login and not settings.is_production and not request.headers.get("X-Force-Auth"):
        res = await db.execute(select(User).where(User.is_active.is_(True)).order_by(User.created_at.asc()))
        user = res.scalars().first()
        if user:
            return AuthContext(
                user_id=user.id,
                username=user.username,
                workspace_id=user.workspace_id,
                role=user.role,
                auth_method="dev_auto",
                scopes=["read", "write", "mcp", "publish", "admin"],
            )

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")


async def require_mcp_auth(
    db: AsyncSession = Depends(get_db),
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> AuthContext:
    """Strict auth for /mcp: NEVER permits anonymous or dev_auto access."""
    if x_api_key:
        ctx = await _resolve_api_key(db, x_api_key)
        if ctx and "mcp" in ctx.scopes:
            return ctx
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        ctx = await (_resolve_api_key(db, token) if token.startswith("omni_live_") else _resolve_jwt(db, token))
        if ctx and ("mcp" in ctx.scopes or ctx.role == "admin"):
            return ctx
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="MCP endpoint requires valid Bearer token or X-API-Key",
    )


def require_role(*allowed_roles: str):
    async def _checker(auth: AuthContext = Depends(get_current_auth)) -> AuthContext:
        if auth.role not in allowed_roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role permissions")
        return auth

    return _checker


async def authenticate_executor_pairing_token(db: AsyncSession, pairing_token: str) -> ExecutorNode | None:
    """Verify executor node pairing_token against ExecutorNode.pairing_token_hash."""
    if not pairing_token:
        return None
    token_hash = sha256_hex(pairing_token.strip())
    res = await db.execute(
        select(ExecutorNode).where(
            ExecutorNode.pairing_token_hash == token_hash,
            ExecutorNode.is_revoked.is_(False),
        )
    )
    return res.scalar_one_or_none()
