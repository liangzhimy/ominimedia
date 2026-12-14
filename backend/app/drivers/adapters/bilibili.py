"""Bilibili (B站创作中心) deep browser adapter."""
from .base_adapter import PlatformAdapterSpec

BILIBILI_ADAPTER = PlatformAdapterSpec(
    platform="bilibili",
    region="china",
    creator_url="https://member.bilibili.com/platform/upload/video/frame",
    login_url="https://passport.bilibili.com/login",
    image_tab_selector="a:has-text('专栏投稿')",
    video_tab_selector="a:has-text('视频投稿')",
    file_input_selector="input[type='file'][accept*='mp4'], input[type='file']",
    title_selector="input[placeholder*='请输入稿件标题']",
    body_selector="div.ql-editor, textarea[placeholder*='填写更全面的相关信息']",
    hashtag_selector="input[placeholder*='按回车键Enter创建标签']",
    upload_progress_done_selector="span:has-text('上传完成'), div:has-text('100%')",
    schedule_toggle_selector="span:has-text('定时发布')",
    draft_button_selector="span:has-text('存草稿')",
    publish_button_selector="span.submit-add, button:has-text('立即投稿')",
    extra_steps=["select_tech_partition", "check_16x9_cover_crop"],
)
