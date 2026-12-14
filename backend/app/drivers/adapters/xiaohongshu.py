"""Xiaohongshu (小红书) Creator Studio deep browser adapter."""
from .base_adapter import PlatformAdapterSpec

XIAOHONGSHU_ADAPTER = PlatformAdapterSpec(
    platform="xiaohongshu",
    region="china",
    creator_url="https://creator.xiaohongshu.com/publish/publish",
    login_url="https://creator.xiaohongshu.com/login",
    image_tab_selector="div.creator-tab:has-text('上传图文'), span:has-text('上传图文')",
    video_tab_selector="div.creator-tab:has-text('上传视频'), span:has-text('上传视频')",
    file_input_selector="input.upload-input[type='file'], input[type='file']",
    title_selector="input[placeholder*='填写标题'], input.d-text",
    body_selector="div#post-textarea, div.ql-editor, div[contenteditable='true']",
    hashtag_selector="button:has-text('# 话题'), div#post-textarea",
    upload_progress_done_selector="span:has-text('上传成功'), div:has-text('100%')",
    schedule_toggle_selector="label:has-text('定时发布')",
    draft_button_selector="button:has-text('暂存离开')",
    publish_button_selector="button.publishBtn, button:has-text('发布')",
    extra_steps=["enforce_20_char_title", "inject_topic_suggestions", "verify_3x4_cards"],
)
