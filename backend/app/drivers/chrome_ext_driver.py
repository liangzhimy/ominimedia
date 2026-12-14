"""Engine 2a: Chrome MV3 Companion Extension Driver (WebCrypto AES-GCM local vault, zero-cookie-leak)."""
from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from ..core.events import event_bus
from ..models import Account, utcnow
from ..schemas import UnifiedContentPackage
from .adapters import get_platform_adapter
from .base import BasePublishDriver, GeoIsolationError, PublishResult, RiskChallengeError, SessionHealth


class ChromeExtensionDriver(BasePublishDriver):
    name = "chrome_ext"

    async def publish(
        self,
        account: Account,
        package: UnifiedContentPackage,
        *,
        credentials: dict[str, Any],
        simulate_risk: str = "",
    ) -> PublishResult:
        # Enforce strict geo-IP isolation: China accounts ONLY route to region='china' nodes
        nodes = event_bus.list_online_executors(
            account.workspace_id,
            region=account.region,
            capability="chrome_ext",
        )
        if not nodes:
            # Check if mismatched-region node exists to report accurate geo-isolation block
            other_nodes = event_bus.list_online_executors(account.workspace_id, capability="chrome_ext")
            if other_nodes and account.region == "china":
                raise GeoIsolationError(
                    f"Geo-IP isolation blocked: China account '{account.display_name}' refused overseas Chrome Extension node"
                )
            return PublishResult(
                ok=False,
                driver_name=self.name,
                status="failed",
                error="No online Chrome MV3 companion extension matching account region",
            )

        if simulate_risk:
            raise RiskChallengeError(
                f"Chrome MV3 extension encountered {simulate_risk} verification on {account.platform}",
                risk_type=simulate_risk,
                executor_node_id=nodes[0].node_id,
                driver_name=self.name,
            )

        node = nodes[0]
        adapter = get_platform_adapter(account.platform)
        plan = adapter.build_execution_plan(
            modality=package.modality,
            title=package.title,
            body=package.body,
            hashtags=package.hashtags,
            publish_mode=package.publish_mode,
            scheduled_at=package.scheduled_at.isoformat() if package.scheduled_at else None,
            media_count=len(package.media_urls),
        )
        resp = await event_bus.send_rpc(
            node.node_id,
            "chrome_ext.publish",
            {
                "account_id": account.id,
                "platform": account.platform,
                "package": package.model_dump(mode="json"),
                "adapter_plan": plan,
            },
            timeout=60.0,
        )
        if resp.get("risk_detected"):
            raise RiskChallengeError(
                resp.get("error", "Risk challenge detected in Chrome extension"),
                risk_type=resp.get("risk_type", "slider"),
                screenshot_b64=resp.get("screenshot_b64", ""),
                executor_node_id=node.node_id,
                driver_name=self.name,
            )
        if not resp.get("ok"):
            return PublishResult(
                ok=False,
                driver_name=self.name,
                status="failed",
                executor_node_id=node.node_id,
                error=resp.get("error", "Chrome extension publish failed"),
            )
        return PublishResult(
            ok=True,
            driver_name=self.name,
            status="draft_saved" if package.publish_mode == "draft" else "published",
            external_post_id=resp.get("external_post_id", f"ext_{uuid.uuid4().hex[:10]}"),
            external_url=resp.get("external_url", adapter.creator_url),
            executor_node_id=node.node_id,
            metadata={"via": "chrome_mv3_extension", "adapter_steps": len(plan["steps"])},
        )

    async def check_session(
        self,
        account: Account,
        *,
        credentials: dict[str, Any],
    ) -> SessionHealth:
        nodes = event_bus.list_online_executors(
            account.workspace_id, region=account.region, capability="chrome_ext"
        )
        if not nodes:
            return SessionHealth(
                healthy=False,
                status="expiring",
                driver_name=self.name,
                message="Chrome MV3 companion extension offline (cookies safely encrypted locally)",
            )
        return SessionHealth(
            healthy=True,
            status="healthy",
            driver_name=self.name,
            message=f"Extension node '{nodes[0].name}' online & ready",
            expires_at=utcnow() + timedelta(days=14),
        )
