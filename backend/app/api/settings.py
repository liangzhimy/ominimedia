"""System Settings Center: Encrypted LLM/VLM/Embedding router, Alert channels, Connectivity & Alert testing."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.alerts import send_alert
from ..core.security import (
    AuthContext,
    decrypt_secret,
    encrypt_secret,
    get_current_auth,
    mask_secret,
)
from ..database import get_db
from ..models import AppSetting
from ..schemas import SettingsBatchRequest
from ..services.llm_gateway import llm_gateway

router = APIRouter(prefix="/api/settings", tags=["settings"])

DEFAULT_SETTING_KEYS = [
    ("llm_provider", "llm", False, "模型提供商 (openai_compat / gemini / claude / deepseek / qwen)"),
    ("llm_base_url", "llm", False, "API Base URL"),
    ("llm_api_key", "llm", True, "大模型 API Key（AES-256-GCM 加密落盘，绝不明文回显）"),
    ("llm_fast_model", "llm", False, "快速路由模型（摘要/分类/互动）"),
    ("llm_strong_model", "llm", False, "旗舰强推理模型（深度主笔/对抗审稿）"),
    ("vlm_model", "llm", False, "VLM 视觉自愈模型（Android GUI 坐标定位）"),
    ("embedding_model", "llm", False, "Embedding 语义聚类向量模型"),
    ("alert_feishu_webhook", "alerts", True, "飞书群机器人 Webhook URL"),
    ("alert_dingtalk_webhook", "alerts", True, "钉钉群机器人 Webhook URL"),
    ("alert_telegram_bot_token", "alerts", True, "Telegram Bot Token"),
    ("alert_telegram_chat_id", "alerts", False, "Telegram Chat ID"),
    ("alert_generic_webhook", "alerts", False, "自定义告警 Webhook URL"),
    ("alert_generic_webhook_secret", "alerts", True, "自定义 Webhook HMAC-SHA256 Secret"),
]


@router.get("")
async def get_settings_list(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(AppSetting).where(AppSetting.workspace_id == auth.workspace_id))
    stored = {r.key: r for r in res.scalars().all()}
    items = []
    seen = set()
    for key, cat, is_secret, desc in DEFAULT_SETTING_KEYS:
        seen.add(key)
        row = stored.get(key)
        raw_val = decrypt_secret(row.value_encrypted) if row else ""
        items.append(
            {
                "key": key,
                "category": cat,
                "is_secret": is_secret,
                "description": desc,
                "has_value": bool(raw_val),
                "display_value": mask_secret(raw_val) if is_secret else raw_val,
            }
        )
    for key, row in stored.items():
        if key not in seen:
            raw_val = decrypt_secret(row.value_encrypted)
            items.append(
                {
                    "key": key,
                    "category": row.category,
                    "is_secret": row.is_secret,
                    "description": row.description,
                    "has_value": bool(raw_val),
                    "display_value": mask_secret(raw_val) if row.is_secret else raw_val,
                }
            )
    return {"items": items, "llm_stats": llm_gateway.stats}


@router.put("")
async def save_settings_batch(
    payload: SettingsBatchRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    saved_keys: list[str] = []
    for item in payload.items:
        # If secret field contains masked bullets, skip overwrite so existing secret is preserved
        if item.is_secret and "••••" in item.value:
            continue
        res = await db.execute(
            select(AppSetting).where(AppSetting.workspace_id == auth.workspace_id, AppSetting.key == item.key)
        )
        row = res.scalar_one_or_none()
        encrypted = encrypt_secret(item.value) if item.value else ""
        if row:
            row.value_encrypted = encrypted
            row.category = item.category
            row.is_secret = item.is_secret
            if item.description:
                row.description = item.description
        else:
            db.add(
                AppSetting(
                    workspace_id=auth.workspace_id,
                    key=item.key,
                    category=item.category,
                    value_encrypted=encrypted,
                    is_secret=item.is_secret,
                    description=item.description,
                )
            )
        saved_keys.append(item.key)
    await db.flush()
    return {"ok": True, "saved": saved_keys}


@router.post("/test-llm")
async def test_llm_connectivity(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    return await llm_gateway.test_connectivity(db, auth.workspace_id)


@router.post("/test-alert")
async def test_alert_channel(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    return await send_alert(
        db,
        auth.workspace_id,
        title="OmniMedia Studio v2.0 告警通路连通性测试",
        message="这是一条来自系统设置中心的实时告警验证消息，Web 控制台与已配置的飞书/钉钉/Telegram/Webhook 通道均已触发。",
        severity="info",
    )
