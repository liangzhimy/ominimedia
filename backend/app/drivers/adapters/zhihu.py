"""Zhihu (知乎专栏/创作中心) deep browser adapter."""
from .base_adapter import PlatformAdapterSpec

ZHIHU_ADAPTER = PlatformAdapterSpec(
    platform="zhihu",
    region="china",
    creator_url="https://zhuanlan.zhihu.com/write",
    login_url="https://www.zhihu.com/signin",
    image_tab_selector="button:has-text('写文章')",
    video_tab_selector="button:has-text('发视频')",
    file_input_selector="input[type='file'][accept*='image'], input[type='file']",
    title_selector="textarea[placeholder*='请输入标题']",
    body_selector="div.public-DraftEditor-content, div[contenteditable='true']",
    hashtag_selector="input[placeholder*='搜索话题']",
    upload_progress_done_selector="img.UploadPicture-preview, div.VideoUpload-done",
    schedule_toggle_selector="button:has-text('定时发布')",
    draft_button_selector="button:has-text('草稿已保存')",
    publish_button_selector="button:has-text('发布')",
    extra_steps=["set_zhuanlan_cover", "attach_topics_max_5"],
)
