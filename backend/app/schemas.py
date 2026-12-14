"""Pydantic v2 request/response schemas and UnifiedContentPackage."""
from __future__ import annotations

from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field


# --- Unified Content Package (Cross-network Driver Contract) ---

class SignedMediaItem(BaseModel):
    storage_key: str
    local_path: str = ""
    signed_url: str
    sha256: str
    kind: str = "image"  # image | video | audio | cover
    width: int = 0
    height: int = 0
    duration: float = 0.0
    filename: str = ""


class UnifiedContentPackage(BaseModel):
    job_id: str
    variant_id: str
    workspace_id: str
    platform: str
    modality: str
    target_language: str = "zh"
    title: str
    body: str
    html_body: str = ""
    hashtags: list[str] = Field(default_factory=list)
    publish_mode: str = "auto"  # auto | draft
    scheduled_at: datetime | None = None
    media_files: list[str] = Field(default_factory=list)
    media_urls: list[SignedMediaItem] = Field(default_factory=list)
    extra: dict[str, Any] = Field(default_factory=dict)


# --- Auth ---

class LoginRequest(BaseModel):
    username: str
    password: str


class ApiKeyCreateRequest(BaseModel):
    name: str
    scopes: list[str] = Field(default_factory=lambda: ["read", "write", "mcp", "publish"])
    expires_days: int | None = None


# --- Sources & Ingestion ---

class SourceCreateRequest(BaseModel):
    name: str
    region: str = "global"  # global | china
    source_type: str = "rss"
    url: str
    language: str = "en"
    niche: str = "ai_tech"
    poll_interval_minutes: int = 30
    weight: float = 1.0
    enabled: bool = True
    config_json: dict[str, Any] = Field(default_factory=dict)


class SourceUpdateRequest(BaseModel):
    name: str | None = None
    weight: float | None = None
    poll_interval_minutes: int | None = None
    enabled: bool | None = None


class UniversalFeedRequest(BaseModel):
    url: str
    title: str = ""
    content: str = ""
    language: str = "en"
    region: str = "global"
    niche: str = "ai_tech"
    media_type: str = "article"  # article | video | thread | paper
    heat_score: float = 82.0


# --- Content Factory ---

class ProduceContentRequest(BaseModel):
    cluster_id: str | None = None
    signal_id: str | None = None
    platforms: list[str] = Field(default_factory=lambda: ["xiaohongshu", "douyin", "wechat_mp", "x_twitter"])
    target_language: str = "zh"
    modalities: list[str] = Field(default_factory=lambda: ["image_cards", "short_video", "long_article", "thread"])
    theme: str = "editorial_warm"
    ab_testing: bool = False
    ab_variants_count: int = 2
    breaking_sprint: bool = False
    quality_threshold: int = 85
    video_dub_source_url: str = ""


class VariantUpdateRequest(BaseModel):
    title: str | None = None
    body: str | None = None
    html_body: str | None = None
    hashtags: list[str] | None = None
    theme: str | None = None


class PartialRewriteRequest(BaseModel):
    field: str = "title"  # title | body | hook
    instruction: str = "更有冲击力、降低 AI 味、增加具体数据"


class RerenderThemeRequest(BaseModel):
    theme: str = "editorial_warm"


# --- Accounts ---

class AccountCreateRequest(BaseModel):
    platform: str
    region: str = "china"
    handle: str
    display_name: str
    driver_chain: list[str] = Field(default_factory=lambda: ["chrome_ext", "chrome_cdp", "mobile_emu"])
    publish_mode: str = "auto"
    daily_limit: int = 10
    proxy_url: str = ""
    cdp_endpoint: str = ""
    adb_device_id: str = ""
    chrome_profile: str = ""
    persona_prompt: str = "专业、克制、信息密度极高的科技与商业主笔。"
    credentials: dict[str, Any] = Field(default_factory=dict)
    auto_engage_enabled: bool = True
    warmup_enabled: bool = False


class AccountUpdateRequest(BaseModel):
    display_name: str | None = None
    driver_chain: list[str] | None = None
    publish_mode: str | None = None
    daily_limit: int | None = None
    proxy_url: str | None = None
    cdp_endpoint: str | None = None
    adb_device_id: str | None = None
    chrome_profile: str | None = None
    persona_prompt: str | None = None
    credentials: dict[str, Any] | None = None
    auto_engage_enabled: bool | None = None
    warmup_enabled: bool | None = None
    risk_locked: bool | None = None


# --- Pipelines ---

class PipelineCreateRequest(BaseModel):
    name: str
    description: str = ""
    source_ids: list[str] = Field(default_factory=list)
    target_account_ids: list[str] = Field(default_factory=list)
    target_languages: list[str] = Field(default_factory=lambda: ["zh"])
    modalities: list[str] = Field(default_factory=lambda: ["image_cards", "short_video"])
    schedule_cron: str = "0 */2 * * *"
    breaking_sprint_enabled: bool = True
    ab_testing_enabled: bool = True
    ab_variants_count: int = 2
    quality_threshold: int = 85
    theme: str = "editorial_warm"
    enabled: bool = True


# --- Executors & Takeover ---

class ExecutorNodeCreateRequest(BaseModel):
    name: str
    region: str = "china"
    node_type: str = "executor_agent"  # executor_agent | chrome_ext
    capabilities: list[str] = Field(default_factory=lambda: ["chrome_cdp", "mobile_emu"])


class TakeoverActionRequest(BaseModel):
    action: str  # click | drag | type | key | refresh
    x: float = 0
    y: float = 0
    end_x: float = 0
    end_y: float = 0
    text: str = ""
    duration_ms: int = 350


# --- Publish ---

class PublishDispatchRequest(BaseModel):
    variant_id: str
    account_id: str
    scheduled_at: datetime | None = None
    simulate_risk: str = ""  # Optional for testing risk pause: slider | sms | qr_scan
    execute_now: bool = True


# --- Settings ---

class SettingUpsertItem(BaseModel):
    key: str
    value: str
    category: str = "general"
    is_secret: bool = False
    description: str = ""


class SettingsBatchRequest(BaseModel):
    items: list[SettingUpsertItem]


# --- v3.0 Brand Intelligence, Competitor Radar & Compliance Guard ---


class BrandDocCreateRequest(BaseModel):
    title: str
    doc_type: str = "brand_kit"  # brand_kit | article | pdf | product_sheet
    content: str
    brand_palette: dict[str, Any] = Field(default_factory=dict)
    watermark_text: str = ""
    enabled: bool = True


class BrandDocUpdateRequest(BaseModel):
    title: str | None = None
    doc_type: str | None = None
    content: str | None = None
    brand_palette: dict[str, Any] | None = None
    watermark_text: str | None = None
    enabled: bool | None = None


class BrandSearchRequest(BaseModel):
    query: str
    top_k: int = 3
    doc_type: str | None = None


class CompetitorCreateRequest(BaseModel):
    platform: str
    handle: str
    display_name: str
    niche: str = "ai_tech"
    avg_engagement_rate: float = 0.05
    enabled: bool = True


class CompetitorPostIngestItem(BaseModel):
    title: str
    url: str = ""
    views: int = 10000
    likes: int = 800
    engagement_rate: float | None = None


class CompetitorScanRequest(BaseModel):
    posts: list[CompetitorPostIngestItem] = Field(default_factory=list)


class ComplianceRuleCreateRequest(BaseModel):
    platform: str = "all"
    category: str = "ad_law"  # ad_law | platform_ban | brand_taboo
    pattern: str
    severity: str = "warn"  # block | warn
    replacement_hint: str = ""
    enabled: bool = True


class ComplianceScanRequest(BaseModel):
    text: str
    platform: str = "xiaohongshu"
    auto_fix: bool = False


# --- v3.0 Media Studio (Infographics, Storyboard Timeline & Voice/BGM) ---


class InfographicRenderRequest(BaseModel):
    layout: str = "comparison_chart"  # comparison_chart | timeline_flow | hero_overlay
    theme: str = "editorial_warm"
    title: str | None = None
    subtitle: str = ""
    items: list[dict[str, Any]] = Field(default_factory=list)
    watermark_text: str = ""
    anti_dup: bool = True


class SceneItem(BaseModel):
    headline: str
    subline: str = ""
    narration: str = ""
    points: list[str] = Field(default_factory=list)
    duration: float = 3.0
    motion: str = "zoom_in"  # zoom_in | zoom_out | pan_left | pan_right


class VoiceConfigRequest(BaseModel):
    voice_preset: str = "zh-CN-XiaoxiaoNeural"
    bgm_style: str = "warm_pad"  # warm_pad | tech_pulse | cinematic | none
    speed: float = 1.0
    enable_bgm_ducking: bool = True


class SceneTimelineUpdateRequest(BaseModel):
    scenes: list[SceneItem]
    voice_config: VoiceConfigRequest | None = None
    theme: str | None = None
    rerender_video: bool = True


# --- v3.0 Growth Commerce, ROI, Calendar & Collaboration Audit ---


class ConversionLinkCreateRequest(BaseModel):
    target_url: str
    publish_job_id: str | None = None
    account_id: str | None = None
    utm_campaign: str = ""
    short_code: str | None = None


class LeadRecordRequest(BaseModel):
    name: str
    contact: str = ""
    source_note: str = ""
    revenue_usd: float = 0.0


class CostRecordRequest(BaseModel):
    master_id: str | None = None
    variant_id: str | None = None
    category: str = "llm"  # llm | tts | image | video
    provider: str = ""
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None


class CalendarRescheduleRequest(BaseModel):
    scheduled_at: datetime
    force: bool = False


class AuditShareCreateRequest(BaseModel):
    resource_type: str = "master_content"
    resource_id: str
    note: str = ""


class RevisionDiffRequest(BaseModel):
    before_text: str
    after_text: str
    label: str = "content"


# --- v4.0 Flagship "Prism Atelier" (Templates, Campaigns, Viral Lab, Auto-Pilot, Quality) ---


class CreativeTemplateCreateRequest(BaseModel):
    name: str
    category: str = "xiaohongshu_growth"
    platform: str = "xiaohongshu"
    modality: str = "image_cards"
    theme: str = "coral_sunset"
    hook_formula: str = ""
    structure: dict[str, Any] = Field(default_factory=dict)
    prompt_template: str = ""
    sample_metrics: dict[str, Any] = Field(default_factory=dict)


class CampaignLaunchRequest(BaseModel):
    name: str = ""
    template_id: str | None = None
    cluster_id: str | None = None
    platforms: list[str] = Field(default_factory=lambda: ["xiaohongshu", "douyin"])
    modalities: list[str] = Field(default_factory=lambda: ["image_cards", "short_video"])
    target_language: str = "zh"
    theme: str = "coral_sunset"
    render_infographic: bool = True
    infographic_layout: str = "comparison_chart"
    auto_fix_compliance: bool = True
    auto_schedule: bool = False


class ViralScoreRequest(BaseModel):
    variant_id: str | None = None
    platform: str = "xiaohongshu"
    title: str
    body: str
    hashtags: list[str] = Field(default_factory=list)
    save_record: bool = True


class ViralHookGenerateRequest(BaseModel):
    variant_id: str | None = None
    platform: str = "xiaohongshu"
    topic: str
    current_title: str = ""
    target_language: str = "zh"
    count: int = 5


class ApplyHookRequest(BaseModel):
    title: str
    hook_opening: str = ""


class VibrantVisualRenderRequest(BaseModel):
    layout: str = "radar_scorecard"  # radar_scorecard | quote_poster
    theme: str = "coral_sunset"  # coral_sunset | azure_prism | emerald_botanical
    title: str | None = None
    subtitle: str = ""
    quote: str = ""
    dimensions: dict[str, float] = Field(default_factory=dict)
    overall_score: float | None = None
    watermark_text: str = ""
    anti_dup: bool = True


class CalendarAutoFillRequest(BaseModel):
    days: int = 7
    max_jobs: int = 8
    dry_run: bool = False
    platform: str | None = None


class QualityRepairRequest(BaseModel):
    actions: list[str] = Field(
        default_factory=lambda: [
            "unlock_stuck_jobs",
            "clean_temp_cache",
            "ensure_compliance_rules",
            "ensure_builtin_templates",
        ]
    )

