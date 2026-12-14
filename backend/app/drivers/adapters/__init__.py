"""Platform adapter registry covering China & Global creator studios."""
from .base_adapter import PlatformAdapterSpec
from .bilibili import BILIBILI_ADAPTER
from .douyin import DOUYIN_ADAPTER
from .wechat_mp import WECHAT_MP_ADAPTER
from .xiaohongshu import XIAOHONGSHU_ADAPTER
from .youtube import YOUTUBE_ADAPTER
from .zhihu import ZHIHU_ADAPTER

ADAPTERS: dict[str, PlatformAdapterSpec] = {
    "xiaohongshu": XIAOHONGSHU_ADAPTER,
    "douyin": DOUYIN_ADAPTER,
    "wechat_mp": WECHAT_MP_ADAPTER,
    "bilibili": BILIBILI_ADAPTER,
    "zhihu": ZHIHU_ADAPTER,
    "youtube": YOUTUBE_ADAPTER,
}


def get_platform_adapter(platform: str) -> PlatformAdapterSpec:
    if platform in ADAPTERS:
        return ADAPTERS[platform]
    return PlatformAdapterSpec(
        platform=platform,
        region="global" if platform in {"x_twitter", "linkedin", "tiktok", "instagram", "threads", "medium", "wordpress"} else "china",
        creator_url=f"https://creator.{platform}.example/publish",
        login_url=f"https://creator.{platform}.example/login",
        image_tab_selector="button[data-tab='image']",
        video_tab_selector="button[data-tab='video']",
        file_input_selector="input[type='file']",
        title_selector="input[name='title']",
        body_selector="textarea[name='body'], div[contenteditable='true']",
        hashtag_selector="input[name='tags']",
        upload_progress_done_selector=".upload-complete",
        schedule_toggle_selector="input[name='schedule']",
        draft_button_selector="button[data-action='draft']",
        publish_button_selector="button[data-action='publish']",
    )
