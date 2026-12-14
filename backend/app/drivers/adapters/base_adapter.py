"""Platform adapter base contract for Chrome CDP / Playwright & Chrome MV3 automation."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class PlatformAdapterSpec:
    platform: str
    region: str
    creator_url: str
    login_url: str
    image_tab_selector: str
    video_tab_selector: str
    file_input_selector: str
    title_selector: str
    body_selector: str
    hashtag_selector: str
    upload_progress_done_selector: str
    schedule_toggle_selector: str
    draft_button_selector: str
    publish_button_selector: str
    risk_indicators: list[str] = field(
        default_factory=lambda: ["captcha", "slider", "滑块", "验证", "扫码登录", "短信验证"]
    )
    extra_steps: list[str] = field(default_factory=list)

    def build_execution_plan(
        self,
        *,
        modality: str,
        title: str,
        body: str,
        hashtags: list[str],
        publish_mode: str = "auto",
        scheduled_at: str | None = None,
        media_count: int = 0,
    ) -> dict[str, Any]:
        is_video = modality in {"short_video", "video_dub"}
        steps = [
            {"action": "navigate", "url": self.creator_url},
            {"action": "check_risk", "indicators": self.risk_indicators},
            {
                "action": "switch_tab",
                "target": "video" if is_video else "image",
                "selector": self.video_tab_selector if is_video else self.image_tab_selector,
            },
        ]
        if media_count > 0:
            steps.append(
                {
                    "action": "upload_files_datatransfer",
                    "selector": self.file_input_selector,
                    "count": media_count,
                }
            )
            if is_video:
                steps.append(
                    {
                        "action": "wait_upload_100_percent",
                        "selector": self.upload_progress_done_selector,
                        "timeout_sec": 120,
                    }
                )
        steps.extend(
            [
                {"action": "fill_title", "selector": self.title_selector, "value": title},
                {"action": "fill_body", "selector": self.body_selector, "value": body},
                {"action": "insert_hashtags", "selector": self.hashtag_selector, "tags": hashtags},
            ]
        )
        if scheduled_at:
            steps.append(
                {
                    "action": "set_schedule",
                    "selector": self.schedule_toggle_selector,
                    "scheduled_at": scheduled_at,
                }
            )
        steps.append(
            {
                "action": "submit",
                "mode": publish_mode,
                "selector": self.draft_button_selector if publish_mode == "draft" else self.publish_button_selector,
            }
        )
        return {
            "platform": self.platform,
            "region": self.region,
            "creator_url": self.creator_url,
            "steps": steps,
            "extra_steps": self.extra_steps,
        }
