"""OmniMedia Studio v3.0 world-class upgrade schema migration.

Adds 7 new multi-tenant tables:
- brand_knowledge_docs
- competitor_accounts
- competitor_posts
- compliance_rules
- conversion_links
- cost_ledgers
- audit_logs

And adds 3 nullable v3.0 columns to content_variants:
- compliance_report_json
- cost_usd
- voice_config_json

Revision ID: 0002_v3_world_class_upgrade
Revises: 0001_initial_v2
Create Date: 2026-12-14
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from backend.app.database import Base
from backend.app import models  # noqa: F401

revision = "0002_v3_world_class_upgrade"
down_revision = "0001_initial_v2"
branch_labels = None
depends_on = None

V3_NEW_TABLES = [
    "brand_knowledge_docs",
    "competitor_accounts",
    "competitor_posts",
    "compliance_rules",
    "conversion_links",
    "cost_ledgers",
    "audit_logs",
]


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # Create any missing v3.0 tables safely (idempotent across fresh & existing v2.0 DBs)
    for tbl_name in V3_NEW_TABLES:
        if tbl_name not in existing_tables and tbl_name in Base.metadata.tables:
            Base.metadata.tables[tbl_name].create(bind=bind, checkfirst=True)

    # Add nullable v3.0 columns to content_variants if missing
    if "content_variants" in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns("content_variants")}
        if "compliance_report_json" not in existing_cols:
            op.add_column("content_variants", sa.Column("compliance_report_json", sa.JSON(), nullable=True))
        if "cost_usd" not in existing_cols:
            op.add_column("content_variants", sa.Column("cost_usd", sa.Float(), nullable=True, server_default="0.0"))
        if "voice_config_json" not in existing_cols:
            op.add_column("content_variants", sa.Column("voice_config_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    for tbl_name in reversed(V3_NEW_TABLES):
        if tbl_name in existing_tables:
            op.drop_table(tbl_name)

    if "content_variants" in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns("content_variants")}
        with op.batch_alter_table("content_variants") as batch_op:
            for col in ("voice_config_json", "cost_usd", "compliance_report_json"):
                if col in existing_cols:
                    batch_op.drop_column(col)
