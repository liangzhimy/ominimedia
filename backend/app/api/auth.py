"""Auth, Workspace, RBAC, and API Key management endpoints."""
from __future__ import annotations

from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import (
    AuthContext,
    create_access_token,
    generate_api_key,
    get_current_auth,
    require_role,
    verify_password,
)
from ..database import get_db
from ..models import ApiKey, User, Workspace, utcnow
from ..schemas import ApiKeyCreateRequest, LoginRequest

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
async def login(payload: LoginRequest, response: Response, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(User).where(User.username == payload.username, User.is_active.is_(True)))
    user = res.scalar_one_or_none()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")

    token = create_access_token(user.id, user.workspace_id, user.role)
    response.set_cookie(
        key="omni_session",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24 * 7,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "username": user.username,
            "role": user.role,
            "workspace_id": user.workspace_id,
        },
    }


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie("omni_session")
    return {"ok": True}


@router.get("/me")
async def me(auth: AuthContext = Depends(get_current_auth), db: AsyncSession = Depends(get_db)):
    ws = await db.get(Workspace, auth.workspace_id)
    return {
        "user_id": auth.user_id,
        "username": auth.username,
        "role": auth.role,
        "workspace_id": auth.workspace_id,
        "workspace_name": ws.name if ws else "Default",
        "plan": ws.plan if ws else "private_flagship",
        "auth_method": auth.auth_method,
        "scopes": auth.scopes,
    }


@router.get("/api-keys")
async def list_api_keys(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(ApiKey)
        .where(ApiKey.workspace_id == auth.workspace_id)
        .order_by(desc(ApiKey.created_at))
    )
    return [
        {
            "id": k.id,
            "name": k.name,
            "key_prefix": k.key_prefix,
            "scopes": k.scopes,
            "is_active": k.is_active,
            "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
            "expires_at": k.expires_at.isoformat() if k.expires_at else None,
            "created_at": k.created_at.isoformat() if k.created_at else None,
        }
        for k in res.scalars().all()
    ]


@router.post("/api-keys")
async def create_api_key(
    payload: ApiKeyCreateRequest,
    auth: AuthContext = Depends(require_role("admin", "editor")),
    db: AsyncSession = Depends(get_db),
):
    raw_key, prefix, key_hash = generate_api_key()
    expires_at = utcnow() + timedelta(days=payload.expires_days) if payload.expires_days else None
    row = ApiKey(
        workspace_id=auth.workspace_id,
        user_id=auth.user_id,
        name=payload.name,
        key_prefix=prefix,
        key_hash=key_hash,
        scopes=payload.scopes,
        expires_at=expires_at,
    )
    db.add(row)
    await db.flush()
    return {
        "id": row.id,
        "name": row.name,
        "key_prefix": row.key_prefix,
        "api_key": raw_key,  # Returned once on creation; never stored in plaintext!
        "scopes": row.scopes,
    }


@router.delete("/api-keys/{key_id}")
async def revoke_api_key(
    key_id: str,
    auth: AuthContext = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    row = await db.get(ApiKey, key_id)
    if not row or row.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="API key not found")
    row.is_active = False
    return {"ok": True, "id": key_id}
