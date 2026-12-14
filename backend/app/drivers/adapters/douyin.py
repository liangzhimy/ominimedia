"""Douyin (抖音创作者服务平台) deep browser adapter."""
from .base_adapter import PlatformAdapterSpec

DOUYIN_ADAPTER = PlatformAdapterSpec(
    platform="douyin",
    region="china",
    creator_url="https://creator.douyin.com/creator-micro/content/upload",
    login_url="https://creator.douyin.com/",
    image_tab_selector="div:has-text('发布图文')",
    video_tab_selector="div:has-text('发布视频')",
    file_input_selector="input[type='file'][accept*='video'], input[type='file']",
    title_selector="input[placeholder*='填写作品标题'], input[placeholder*='标题']",
    body_selector="div.zone-container[contenteditable='true'], div[data-placeholder*='作品简介']",
    hashtag_selector="span:has-text('#添加话题')",
    upload_progress_done_selector="span:has-text('重新上传'), div:has-text('上传成功')",
    schedule_toggle_selector="label:has-text('定时发布')",
    draft_button_selector="button:has-text('暂存离开')",
    publish_button_selector="button:has-text('发布')",
    extra_steps=["wait_transcode_preview", "select_vertical_cover_9x16"],
)
