"""Account Matrix, 3-Mode Fallback Chain, OAuth2 Flow, QR Login Wizard, Fingerprint CDP & ADB Binding."""
from __future__ import annotations

from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import AuthContext, decrypt_json_secret, encrypt_json_secret, get_current_auth
from ..database import get_db
from ..drivers.api_driver import build_oauth_authorize_url, exchange_oauth_code
from ..drivers.chrome_cdp_driver import generate_qr_login_session
from ..drivers.mobile_emu_driver import discover_adb_devices
from ..models import Account, PromptVersion, utcnow
from ..schemas import AccountCreateRequest, AccountUpdateRequest
from ..services.publish_scheduler import patrol_account_sessions

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


def _ser_account(a: Account) -> dict:
    # NEVER return plaintext secrets or decrypted tokens to the frontend!
    creds_meta = decrypt_json_secret(a.credentials_encrypted)
    return {
        "id": a.id,
        "platform": a.platform,
        "region": a.region,
        "handle": a.handle,
        "display_name": a.display_name,
        "driver_chain": a.driver_chain_json or [],
        "publish_mode": a.publish_mode,
        "daily_limit": a.daily_limit,
        "published_today": a.published_today,
        "session_status": a.session_status,
        "session_expires_at": a.session_expires_at.isoformat() if a.session_expires_at else None,
        "has_credentials": bool(a.credentials_encrypted),
        "has_storage_state": bool(creds_meta.get("storage_state")),
        "proxy_url": a.proxy_url,
        "cdp_endpoint": a.cdp_endpoint,
        "adb_device_id": a.adb_device_id,
        "chrome_profile": a.chrome_profile,
        "persona_prompt": a.persona_prompt,
        "auto_engage_enabled": a.auto_engage_enabled,
        "warmup_enabled": a.warmup_enabled,
        "risk_locked": a.risk_locked,
        "last_checked_at": a.last_checked_at.isoformat() if a.last_checked_at else None,
    }


@router.get("")
async def list_accounts(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Account).where(Account.workspace_id == auth.workspace_id).order_by(desc(Account.created_at))
    )
    return [_ser_account(a) for a in res.scalars().all()]


@router.post("")
async def create_account(
    payload: AccountCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    acc = Account(
        workspace_id=auth.workspace_id,
        platform=payload.platform,
        region=payload.region,
        handle=payload.handle,
        display_name=payload.display_name,
        driver_chain_json=payload.driver_chain,
        publish_mode=payload.publish_mode,
        daily_limit=payload.daily_limit,
        proxy_url=payload.proxy_url,
        cdp_endpoint=payload.cdp_endpoint,
        adb_device_id=payload.adb_device_id,
        chrome_profile=payload.chrome_profile or f"profile_{payload.platform}",
        persona_prompt=payload.persona_prompt,
        credentials_encrypted=encrypt_json_secret(payload.credentials) if payload.credentials else "",
        auto_engage_enabled=payload.auto_engage_enabled,
        warmup_enabled=payload.warmup_enabled,
    )
    db.add(acc)
    await db.flush()
    db.add(
        PromptVersion(
            workspace_id=auth.workspace_id,
            account_id=acc.id,
            version_number=1,
            persona_prompt=acc.persona_prompt,
            rationale="创建账号初始人设 v1",
            is_active=True,
        )
    )
    return _ser_account(acc)


@router.patch("/{account_id}")
async def update_account(
    account_id: str,
    payload: AccountUpdateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    acc = await db.get(Account, account_id)
    if not acc or acc.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="Account not found")
    if payload.display_name is not None:
        acc.display_name = payload.display_name
    if payload.driver_chain is not None:
        acc.driver_chain_json = payload.driver_chain
    if payload.publish_mode is not None:
        acc.publish_mode = payload.publish_mode
    if payload.daily_limit is not None:
        acc.daily_limit = payload.daily_limit
    if payload.proxy_url is not None:
        acc.proxy_url = payload.proxy_url
    if payload.cdp_endpoint is not None:
        acc.cdp_endpoint = payload.cdp_endpoint
    if payload.adb_device_id is not None:
        acc.adb_device_id = payload.adb_device_id
    if payload.chrome_profile is not None:
        acc.chrome_profile = payload.chrome_profile
    if payload.persona_prompt is not None:
        acc.persona_prompt = payload.persona_prompt
    if payload.credentials is not None:
        existing = decrypt_json_secret(acc.credentials_encrypted)
        existing.update(payload.credentials)
        acc.credentials_encrypted = encrypt_json_secret(existing)
    if payload.auto_engage_enabled is not None:
        acc.auto_engage_enabled = payload.auto_engage_enabled
    if payload.warmup_enabled is not None:
        acc.warmup_enabled = payload.warmup_enabled
    if payload.risk_locked is not None:
        acc.risk_locked = payload.risk_locked
        if not payload.risk_locked and acc.session_status == "risk_locked":
            acc.session_status = "healthy"
    return _ser_account(acc)


@router.delete("/{account_id}")
async def delete_account(
    account_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    acc = await db.get(Account, account_id)
    if not acc or acc.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="Account not found")
    await db.delete(acc)
    return {"ok": True}


@router.post("/patrol")
async def patrol_all(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    reports = await patrol_account_sessions(db, workspace_id=auth.workspace_id)
    return {"checked": len(reports), "reports": reports}


@router.get("/adb-devices")
async def list_adb_devices(auth: AuthContext = Depends(get_current_auth)):
    return {"devices": await discover_adb_devices()}


# --- OAuth2 Authorization Flow ---

@router.get("/{account_id}/oauth/authorize")
async def get_oauth_url(
    account_id: str,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    acc = await db.get(Account, account_id)
    if not acc or acc.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="Account not found")
    redirect_uri = f"{str(request.base_url).rstrip('/')}/api/accounts/{account_id}/oauth/callback"
    return build_oauth_authorize_url(acc.platform, acc.id, redirect_uri)


@router.post("/{account_id}/oauth/callback")
async def oauth_callback(
    account_id: str,
    code: str,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    acc = await db.get(Account, account_id)
    if not acc or acc.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="Account not found")
    redirect_uri = f"{str(request.base_url).rstrip('/')}/api/accounts/{account_id}/oauth/callback"
    tok = await exchange_oauth_code(acc.platform, code, redirect_uri)
    existing = decrypt_json_secret(acc.credentials_encrypted)
    existing.update(tok)
    acc.credentials_encrypted = encrypt_json_secret(existing)
    acc.session_status = "healthy"
    acc.session_expires_at = utcnow() + timedelta(days=30)
    return {"ok": True, "mode": tok.get("mode"), "account": _ser_account(acc)}


# --- QR Code Login Wizard ---

@router.post("/{account_id}/qr-login/start")
async def start_qr_login(
    account_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    acc = await db.get(Account, account_id)
    if not acc or acc.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="Account not found")
    return await generate_qr_login_session(acc)


@router.post("/{account_id}/qr-login/confirm")
async def confirm_qr_login(
    account_id: str,
    session_id: str = "qr_manual",
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    acc = await db.get(Account, account_id)
    if not acc or acc.workspace_id != auth.workspace_id:
        raise HTTPException(status_code=404, detail="Account not found")
    existing = decrypt_json_secret(acc.credentials_encrypted)
    existing["storage_state"] = {
        "cookies": [{"name": "omni_qr_session", "value": session_id, "domain": f".{acc.platform}.com", "path": "/"}],
        "origins": [],
    }
    acc.credentials_encrypted = encrypt_json_secret(existing)
    acc.session_status = "healthy"
    acc.risk_locked = False
    acc.session_expires_at = utcnow() + timedelta(days=21)
    return {"ok": True, "encrypted_saved": True, "account": _ser_account(acc)}
