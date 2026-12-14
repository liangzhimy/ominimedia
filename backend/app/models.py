"""Multi-tenant SQLAlchemy 2.0 ORM models for OmniMedia Studio v2.0.

Every domain table carries `workspace_id` to guarantee tenant isolation and smooth
evolution from single-owner private deployment to commercial multi-tenant SaaS.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str = "") -> str:
    raw = uuid.uuid4().hex[:16]
    return f"{prefix}_{raw}" if prefix else raw


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("ws"))
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    plan: Mapped[str] = mapped_column(String(32), default="private_flagship")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("usr"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(160), default="")
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="admin")  # admin | editor | viewer
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ApiKey(Base):
    __tablename__ = "api_keys"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("key"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    user_id: Mapped[str] = mapped_column(String(48), ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(24), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    scopes: Mapped[list] = mapped_column(JSON, default=lambda: ["read", "write", "mcp", "publish"])
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("src"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    region: Mapped[str] = mapped_column(String(16), default="global")  # global | china
    source_type: Mapped[str] = mapped_column(String(48), nullable=False)
    # x_twitter, youtube, reddit, hackernews, producthunt, github_trending, substack, arxiv, podcast, rss,
    # weibo_hot, zhihu_hot, douyin_hot, xiaohongshu, bilibili, wechat_mp, kr36, custom_url
    url: Mapped[str] = mapped_column(String(1024), nullable=False)
    language: Mapped[str] = mapped_column(String(16), default="en")
    niche: Mapped[str] = mapped_column(String(64), default="ai_tech")
    poll_interval_minutes: Mapped[int] = mapped_column(Integer, default=30)
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_polled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    config_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EventCluster(Base):
    __tablename__ = "event_clusters"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("clu"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    canonical_title: Mapped[str] = mapped_column(String(300), nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="")
    niche: Mapped[str] = mapped_column(String(64), default="ai_tech")
    primary_language: Mapped[str] = mapped_column(String(16), default="en")
    resonance_score: Mapped[float] = mapped_column(Float, default=60.0)  # >= 90 triggers Breaking Sprint
    signal_count: Mapped[int] = mapped_column(Integer, default=1)
    embedding_json: Mapped[list] = mapped_column(JSON, default=list)
    evidence_urls: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(32), default="active")  # active | produced | sprint_triggered | archived
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Signal(Base):
    __tablename__ = "signals"
    __table_args__ = (
        UniqueConstraint("workspace_id", "content_hash", name="uq_signal_ws_hash"),
        Index("ix_signals_ws_created", "workspace_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("sig"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    source_id: Mapped[str | None] = mapped_column(String(48), ForeignKey("sources.id"), nullable=True, index=True)
    cluster_id: Mapped[str | None] = mapped_column(String(48), ForeignKey("event_clusters.id"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(320), nullable=False)
    url: Mapped[str] = mapped_column(String(1024), nullable=False)
    content: Mapped[str] = mapped_column(Text, default="")
    author: Mapped[str] = mapped_column(String(160), default="")
    language: Mapped[str] = mapped_column(String(16), default="en")
    region: Mapped[str] = mapped_column(String(16), default="global")
    media_type: Mapped[str] = mapped_column(String(32), default="article")  # article | video | thread | paper
    heat_score: Mapped[float] = mapped_column(Float, default=70.0)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding_json: Mapped[list] = mapped_column(JSON, default=list)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ViralPattern(Base):
    __tablename__ = "viral_patterns"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("vpat"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    platform: Mapped[str] = mapped_column(String(48), index=True)
    niche: Mapped[str] = mapped_column(String(64), default="ai_tech")
    hook_type: Mapped[str] = mapped_column(String(48), default="contrarian")  # suspense | data | contrarian | tutorial
    title_formula: Mapped[str] = mapped_column(String(240), nullable=False)
    hook_template: Mapped[str] = mapped_column(Text, nullable=False)
    structure_json: Mapped[dict] = mapped_column(JSON, default=dict)
    visual_theme: Mapped[str] = mapped_column(String(48), default="editorial_warm")
    avg_engagement_rate: Mapped[float] = mapped_column(Float, default=0.085)
    usage_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MasterContent(Base):
    __tablename__ = "master_contents"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("mst"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    cluster_id: Mapped[str | None] = mapped_column(String(48), ForeignKey("event_clusters.id"), nullable=True, index=True)
    signal_id: Mapped[str | None] = mapped_column(String(48), ForeignKey("signals.id"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(320), nullable=False)
    thesis: Mapped[str] = mapped_column(Text, default="")
    body_markdown: Mapped[str] = mapped_column(Text, default="")
    evidence_pack_json: Mapped[list] = mapped_column(JSON, default=list)
    language: Mapped[str] = mapped_column(String(16), default="zh")
    status: Mapped[str] = mapped_column(String(32), default="frozen")  # draft | frozen | archived
    quality_score: Mapped[float] = mapped_column(Float, default=0.0)
    editorial_report_json: Mapped[dict] = mapped_column(JSON, default=dict)
    breaking_sprint: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ContentVariant(Base):
    __tablename__ = "content_variants"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("var"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    master_id: Mapped[str] = mapped_column(String(48), ForeignKey("master_contents.id"), index=True)
    platform: Mapped[str] = mapped_column(String(48), index=True)
    target_language: Mapped[str] = mapped_column(String(16), default="zh")
    modality: Mapped[str] = mapped_column(String(32), default="image_cards")
    # image_cards | long_article | thread | short_video | video_dub
    ab_group: Mapped[str] = mapped_column(String(16), default="A")  # A | B | C
    ab_hook_style: Mapped[str] = mapped_column(String(48), default="data")
    ab_winner: Mapped[bool] = mapped_column(Boolean, default=False)
    title: Mapped[str] = mapped_column(String(320), nullable=False)
    body: Mapped[str] = mapped_column(Text, default="")
    html_body: Mapped[str] = mapped_column(Text, default="")
    hashtags_json: Mapped[list] = mapped_column(JSON, default=list)
    script_scenes_json: Mapped[list] = mapped_column(JSON, default=list)
    theme: Mapped[str] = mapped_column(String(48), default="editorial_warm")
    media_assets_json: Mapped[list] = mapped_column(JSON, default=list)  # [{storage_key, sha256, kind, width, height, duration}]
    quality_score: Mapped[float] = mapped_column(Float, default=0.0)
    editorial_report_json: Mapped[dict] = mapped_column(JSON, default=dict)
    rewrite_rounds: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(32), default="ready")  # generating | ready | needs_review | published
    compliance_report_json: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=None)
    cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True, default=0.0)
    voice_config_json: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("acc"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    platform: Mapped[str] = mapped_column(String(48), index=True)
    region: Mapped[str] = mapped_column(String(16), default="china")  # china | global
    handle: Mapped[str] = mapped_column(String(120), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    driver_chain_json: Mapped[list] = mapped_column(
        JSON, default=lambda: ["chrome_ext", "chrome_cdp", "mobile_emu"]
    )
    publish_mode: Mapped[str] = mapped_column(String(24), default="auto")  # auto | draft | approval
    daily_limit: Mapped[int] = mapped_column(Integer, default=10)
    published_today: Mapped[int] = mapped_column(Integer, default=0)
    session_status: Mapped[str] = mapped_column(String(32), default="healthy")  # healthy | expiring | expired | risk_locked
    session_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    credentials_encrypted: Mapped[str] = mapped_column(Text, default="")
    proxy_url: Mapped[str] = mapped_column(String(512), default="")
    cdp_endpoint: Mapped[str] = mapped_column(String(512), default="")  # AdsPower / BitBrowser / Chrome CDP WS
    adb_device_id: Mapped[str] = mapped_column(String(128), default="")
    chrome_profile: Mapped[str] = mapped_column(String(128), default="")
    persona_prompt: Mapped[str] = mapped_column(Text, default="专业、克制、信息密度极高的科技与商业主笔。")
    auto_engage_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    warmup_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    risk_locked: Mapped[bool] = mapped_column(Boolean, default=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PromptVersion(Base):
    __tablename__ = "prompt_versions"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("pv"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    account_id: Mapped[str] = mapped_column(String(48), ForeignKey("accounts.id"), index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    persona_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    source_weights_json: Mapped[dict] = mapped_column(JSON, default=dict)
    rationale: Mapped[str] = mapped_column(Text, default="")
    metrics_baseline_json: Mapped[dict] = mapped_column(JSON, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Pipeline(Base):
    __tablename__ = "pipelines"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("pip"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    source_ids_json: Mapped[list] = mapped_column(JSON, default=list)
    target_account_ids_json: Mapped[list] = mapped_column(JSON, default=list)
    target_languages_json: Mapped[list] = mapped_column(JSON, default=lambda: ["zh"])
    modalities_json: Mapped[list] = mapped_column(JSON, default=lambda: ["image_cards", "short_video"])
    schedule_cron: Mapped[str] = mapped_column(String(64), default="0 */2 * * *")
    breaking_sprint_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    ab_testing_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    ab_variants_count: Mapped[int] = mapped_column(Integer, default=2)
    quality_threshold: Mapped[int] = mapped_column(Integer, default=85)
    theme: Mapped[str] = mapped_column(String(48), default="editorial_warm")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ExecutorNode(Base):
    __tablename__ = "executor_nodes"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("node"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    region: Mapped[str] = mapped_column(String(16), default="china")  # china | global
    node_type: Mapped[str] = mapped_column(String(32), default="executor_agent")  # executor_agent | chrome_ext
    capabilities_json: Mapped[list] = mapped_column(
        JSON, default=lambda: ["chrome_cdp", "mobile_emu"]
    )
    pairing_token_prefix: Mapped[str] = mapped_column(String(24), nullable=False)
    pairing_token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    is_revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(24), default="offline")  # online | busy | offline
    current_ip: Mapped[str] = mapped_column(String(64), default="")
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PublishJob(Base):
    __tablename__ = "publish_jobs"
    __table_args__ = (
        UniqueConstraint("workspace_id", "idempotency_key", name="uq_pubjob_ws_idem"),
    )

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("job"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    variant_id: Mapped[str] = mapped_column(String(48), ForeignKey("content_variants.id"), index=True)
    account_id: Mapped[str] = mapped_column(String(48), ForeignKey("accounts.id"), index=True)
    pipeline_id: Mapped[str | None] = mapped_column(String(48), ForeignKey("pipelines.id"), nullable=True)
    platform: Mapped[str] = mapped_column(String(48), index=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    # pending | queued | running | risk_paused | published | draft_saved | awaiting_approval | failed | cancelled
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    jitter_seconds: Mapped[int] = mapped_column(Integer, default=0)
    driver_used: Mapped[str] = mapped_column(String(32), default="")
    fallback_trace_json: Mapped[list] = mapped_column(JSON, default=list)
    executor_node_id: Mapped[str | None] = mapped_column(String(48), ForeignKey("executor_nodes.id"), nullable=True)
    external_post_id: Mapped[str] = mapped_column(String(160), default="")
    external_url: Mapped[str] = mapped_column(String(1024), default="")
    error_message: Mapped[str] = mapped_column(Text, default="")
    risk_type: Mapped[str] = mapped_column(String(64), default="")  # slider | sms | qr_scan | captcha
    risk_screenshot_key: Mapped[str] = mapped_column(String(256), default="")
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class MetricSnapshot(Base):
    __tablename__ = "metric_snapshots"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("met"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    publish_job_id: Mapped[str] = mapped_column(String(48), ForeignKey("publish_jobs.id"), index=True)
    account_id: Mapped[str] = mapped_column(String(48), ForeignKey("accounts.id"), index=True)
    platform: Mapped[str] = mapped_column(String(48), index=True)
    horizon: Mapped[str] = mapped_column(String(16), default="24h")  # 1h | 24h | 7d | live
    views: Mapped[int] = mapped_column(Integer, default=0)
    likes: Mapped[int] = mapped_column(Integer, default=0)
    comments: Mapped[int] = mapped_column(Integer, default=0)
    shares: Mapped[int] = mapped_column(Integer, default=0)
    saves: Mapped[int] = mapped_column(Integer, default=0)
    engagement_rate: Mapped[float] = mapped_column(Float, default=0.0)
    raw_json: Mapped[dict] = mapped_column(JSON, default=dict)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EngagementTask(Base):
    __tablename__ = "engagement_tasks"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("eng"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    account_id: Mapped[str] = mapped_column(String(48), ForeignKey("accounts.id"), index=True)
    publish_job_id: Mapped[str | None] = mapped_column(String(48), ForeignKey("publish_jobs.id"), nullable=True)
    task_type: Mapped[str] = mapped_column(String(32), default="comment_reply")
    # comment_reply | pinned_cta | warmup_discovery
    external_comment_id: Mapped[str] = mapped_column(String(128), default="")
    comment_author: Mapped[str] = mapped_column(String(120), default="")
    comment_text: Mapped[str] = mapped_column(Text, default="")
    proposed_reply: Mapped[str] = mapped_column(Text, default="")
    sentiment: Mapped[str] = mapped_column(String(24), default="positive")  # positive | neutral | complaint | sensitive
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(24), default="pending")  # pending | approved | executed | rejected
    result_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AppSetting(Base):
    __tablename__ = "app_settings"
    __table_args__ = (
        UniqueConstraint("workspace_id", "key", name="uq_appsetting_ws_key"),
    )

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("set"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    key: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(48), default="general")  # llm | alerts | security | storage | general
    value_encrypted: Mapped[str] = mapped_column(Text, default="")
    is_secret: Mapped[bool] = mapped_column(Boolean, default=False)
    description: Mapped[str] = mapped_column(String(240), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


# --- OmniMedia Studio v3.0 Multi-Tenant Models ---


class BrandKnowledgeDoc(Base):
    __tablename__ = "brand_knowledge_docs"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("bkd"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(32), default="brand_kit")  # brand_kit | article | pdf | product_sheet
    content: Mapped[str] = mapped_column(Text, default="")
    chunks_json: Mapped[list] = mapped_column(JSON, default=list)
    embedding_json: Mapped[list] = mapped_column(JSON, default=list)
    brand_palette_json: Mapped[dict] = mapped_column(JSON, default=dict)
    watermark_text: Mapped[str] = mapped_column(String(160), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CompetitorAccount(Base):
    __tablename__ = "competitor_accounts"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("comp"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    platform: Mapped[str] = mapped_column(String(48), index=True)
    handle: Mapped[str] = mapped_column(String(120), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    niche: Mapped[str] = mapped_column(String(64), default="ai_tech")
    avg_engagement_rate: Mapped[float] = mapped_column(Float, default=0.05)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_scanned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CompetitorPost(Base):
    __tablename__ = "competitor_posts"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("cpost"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    competitor_id: Mapped[str] = mapped_column(String(48), ForeignKey("competitor_accounts.id"), index=True)
    platform: Mapped[str] = mapped_column(String(48), index=True)
    title: Mapped[str] = mapped_column(String(320), nullable=False)
    url: Mapped[str] = mapped_column(String(1024), default="")
    views: Mapped[int] = mapped_column(Integer, default=0)
    likes: Mapped[int] = mapped_column(Integer, default=0)
    engagement_rate: Mapped[float] = mapped_column(Float, default=0.0)
    outlier_multiplier: Mapped[float] = mapped_column(Float, default=1.0)
    deconstruction_json: Mapped[dict] = mapped_column(JSON, default=dict)
    promoted_pattern_id: Mapped[str | None] = mapped_column(String(48), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ComplianceRule(Base):
    __tablename__ = "compliance_rules"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("crule"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    platform: Mapped[str] = mapped_column(String(48), default="all", index=True)
    category: Mapped[str] = mapped_column(String(32), default="ad_law")  # ad_law | platform_ban | brand_taboo
    pattern: Mapped[str] = mapped_column(String(240), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="warn")  # block | warn
    replacement_hint: Mapped[str] = mapped_column(String(240), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ConversionLink(Base):
    __tablename__ = "conversion_links"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("clink"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    short_code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    target_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    publish_job_id: Mapped[str | None] = mapped_column(String(48), ForeignKey("publish_jobs.id"), nullable=True, index=True)
    account_id: Mapped[str | None] = mapped_column(String(48), ForeignKey("accounts.id"), nullable=True, index=True)
    utm_campaign: Mapped[str] = mapped_column(String(120), default="")
    clicks: Mapped[int] = mapped_column(Integer, default=0)
    leads_count: Mapped[int] = mapped_column(Integer, default=0)
    revenue_usd: Mapped[float] = mapped_column(Float, default=0.0)
    leads_json: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CostLedger(Base):
    __tablename__ = "cost_ledgers"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("cost"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    master_id: Mapped[str | None] = mapped_column(String(48), ForeignKey("master_contents.id"), nullable=True, index=True)
    variant_id: Mapped[str | None] = mapped_column(String(48), ForeignKey("content_variants.id"), nullable=True, index=True)
    category: Mapped[str] = mapped_column(String(32), default="llm")  # llm | tts | image | video
    provider: Mapped[str] = mapped_column(String(64), default="")
    model: Mapped[str] = mapped_column(String(120), default="")
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("aud"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    actor_user_id: Mapped[str | None] = mapped_column(String(48), nullable=True)
    actor_name: Mapped[str] = mapped_column(String(120), default="system")
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(64), default="")
    diff_json: Mapped[dict] = mapped_column(JSON, default=dict)
    share_token: Mapped[str | None] = mapped_column(String(96), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# --- OmniMedia Studio v4.0 Flagship "Prism Atelier" Models ---


class CreativeTemplate(Base):
    __tablename__ = "creative_templates"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("tpl"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="xiaohongshu_growth", index=True)
    platform: Mapped[str] = mapped_column(String(48), default="xiaohongshu", index=True)
    modality: Mapped[str] = mapped_column(String(32), default="image_cards")
    theme: Mapped[str] = mapped_column(String(48), default="coral_sunset")
    hook_formula: Mapped[str] = mapped_column(String(280), default="")
    structure_json: Mapped[dict] = mapped_column(JSON, default=dict)
    prompt_template: Mapped[str] = mapped_column(Text, default="")
    sample_metrics_json: Mapped[dict] = mapped_column(JSON, default=dict)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False)
    usage_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CampaignRun(Base):
    __tablename__ = "campaign_runs"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("cmp"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    name: Mapped[str] = mapped_column(String(220), nullable=False)
    template_id: Mapped[str | None] = mapped_column(String(48), ForeignKey("creative_templates.id"), nullable=True, index=True)
    cluster_id: Mapped[str | None] = mapped_column(String(48), ForeignKey("event_clusters.id"), nullable=True, index=True)
    master_id: Mapped[str | None] = mapped_column(String(48), ForeignKey("master_contents.id"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default="completed")  # running | completed | failed
    platforms_json: Mapped[list] = mapped_column(JSON, default=list)
    steps_trace_json: Mapped[list] = mapped_column(JSON, default=list)
    viral_score_avg: Mapped[float] = mapped_column(Float, default=0.0)
    auto_scheduled_count: Mapped[int] = mapped_column(Integer, default=0)
    export_bundle_key: Mapped[str] = mapped_column(String(256), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ViralAnalysisRecord(Base):
    __tablename__ = "viral_analysis_records"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("vlab"))
    workspace_id: Mapped[str] = mapped_column(String(48), ForeignKey("workspaces.id"), index=True)
    variant_id: Mapped[str | None] = mapped_column(String(48), ForeignKey("content_variants.id"), nullable=True, index=True)
    platform: Mapped[str] = mapped_column(String(48), default="xiaohongshu", index=True)
    title: Mapped[str] = mapped_column(String(320), nullable=False)
    body_preview: Mapped[str] = mapped_column(Text, default="")
    overall_score: Mapped[float] = mapped_column(Float, default=0.0)
    dimensions_json: Mapped[dict] = mapped_column(JSON, default=dict)
    suggestions_json: Mapped[list] = mapped_column(JSON, default=list)
    generated_hooks_json: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

