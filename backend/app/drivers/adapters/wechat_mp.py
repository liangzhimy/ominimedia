"""WeChat Official Account (微信公众号后台) deep browser adapter."""
from .base_adapter import PlatformAdapterSpec

WECHAT_MP_ADAPTER = PlatformAdapterSpec(
    platform="wechat_mp",
    region="china",
    creator_url="https://mp.weixin.qq.com/cgi-bin/appmsg?t=media/appmsg_edit_v2&action=edit",
    login_url="https://mp.weixin.qq.com/",
    image_tab_selector="a:has-text('图文消息')",
    video_tab_selector="a:has-text('视频消息')",
    file_input_selector="input[type='file'][accept*='image']",
    title_selector="textarea#title, input#title",
    body_selector="div.edui-body-container, div.ProseMirror",
    hashtag_selector="div.js_article_tags",
    upload_progress_done_selector="div.img_upload_done, img.js_cover_preview",
    schedule_toggle_selector="label:has-text('定时群发')",
    draft_button_selector="button#js_submit, button:has-text('保存为草稿')",
    publish_button_selector="button#js_send, button:has-text('发表')",
    extra_steps=["transfer_external_images_to_wx_cdn", "set_original_declaration"],
)
