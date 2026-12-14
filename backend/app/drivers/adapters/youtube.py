"""YouTube Studio (Shorts / Video) deep browser adapter."""
from .base_adapter import PlatformAdapterSpec

YOUTUBE_ADAPTER = PlatformAdapterSpec(
    platform="youtube",
    region="global",
    creator_url="https://studio.youtube.com/",
    login_url="https://accounts.google.com/",
    image_tab_selector="tp-yt-paper-item:has-text('Create post')",
    video_tab_selector="tp-yt-paper-item:has-text('Upload videos')",
    file_input_selector="input[type='file'][name='Filedata'], input[type='file']",
    title_selector="div#textbox[aria-label*='title']",
    body_selector="div#textbox[aria-label*='Tell viewers']",
    hashtag_selector="input[placeholder*='Add tag']",
    upload_progress_done_selector="span:has-text('Checks complete'), span:has-text('Upload complete')",
    schedule_toggle_selector="tp-yt-paper-radio-button[name='SCHEDULE']",
    draft_button_selector="ytcp-button#close-button",
    publish_button_selector="ytcp-button#done-button",
    extra_steps=["mark_not_made_for_kids", "verify_shorts_9x16_tag"],
)
