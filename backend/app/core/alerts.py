"""Real-time alert dispatcher for Feishu, DingTalk, Telegram, Webhook, and Web Console."""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import AppSetting
from .events import event_bus
from .security import decrypt_secret


async def load_alert_config(db: AsyncSession, workspace_id: str) -> dict[str, str]:
    res = await db.execute(
        select(AppSetting).where(AppSetting.workspace_id == workspace_id, AppSetting.category == "alerts")
    )
    cfg: dict[str, str] = {}
    for row in res.scalars().all():
        cfg[row.key] = decrypt_secret(row.value_encrypted)
    return cfg


async def send_alert(
    db: AsyncSession | None,
    workspace_id: str,
    title: str,
    message: str,
    severity: str = "warning",
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Dispatch alert to Web Console + configured Feishu/DingTalk/Telegram/Webhook channels."""
    payload = {
        "title": title,
        "message": message,
        "severity": severity,
        "extra": extra or {},
        "timestamp": int(time.time()),
    }
    await event_bus.broadcast(workspace_id, "alert.triggered", payload)

    deliveries: dict[str, str] = {"web_console": "sent"}
    if db is None:
        return {"deliveries": deliveries}

    cfg = await load_alert_config(db, workspace_id)
    async with httpx.AsyncClient(timeout=8.0) as client:
        # Feishu webhook
        feishu_url = cfg.get("alert_feishu_webhook", "").strip()
        if feishu_url:
            try:
                resp = await client.post(
                    feishu_url,
                    json={
                        "msg_type": "text",
                        "content": {"text": f"[OmniMedia Studio | {severity.upper()}] {title}\n{message}"},
                    },
                )
                deliveries["feishu"] = f"http_{resp.status_code}"
            except Exception as exc:
                deliveries["feishu"] = f"error:{exc}"

        # DingTalk webhook
        dingtalk_url = cfg.get("alert_dingtalk_webhook", "").strip()
        if dingtalk_url:
            try:
                resp = await client.post(
                    dingtalk_url,
                    json={
                        "msgtype": "markdown",
                        "markdown": {"title": title, "text": f"### {title}\n\n{message}"},
                    },
                )
                deliveries["dingtalk"] = f"http_{resp.status_code}"
            except Exception as exc:
                deliveries["dingtalk"] = f"error:{exc}"

        # Telegram Bot API
        tg_token = cfg.get("alert_telegram_bot_token", "").strip()
        tg_chat = cfg.get("alert_telegram_chat_id", "").strip()
        if tg_token and tg_chat:
            try:
                resp = await client.post(
                    f"https://api.telegram.org/bot{tg_token}/sendMessage",
                    json={"chat_id": tg_chat, "text": f"[{severity.upper()}] {title}\n{message}"},
                )
                deliveries["telegram"] = f"http_{resp.status_code}"
            except Exception as exc:
                deliveries["telegram"] = f"error:{exc}"

        # Generic HMAC-signed Webhook
        webhook_url = cfg.get("alert_generic_webhook", "").strip()
        webhook_secret = cfg.get("alert_generic_webhook_secret", "").strip()
        if webhook_url:
            try:
                raw_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                headers = {"Content-Type": "application/json"}
                if webhook_secret:
                    sig = hmac.new(webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
                    headers["X-Omni-Signature"] = f"sha256={sig}"
                resp = await client.post(webhook_url, content=raw_body, headers=headers)
                deliveries["webhook"] = f"http_{resp.status_code}"
            except Exception as exc:
                deliveries["webhook"] = f"error:{exc}"

    return {"deliveries": deliveries, "payload": payload}
