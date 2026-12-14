"""OmniMedia Studio v4.0 Flagship Prism Atelier schema migration.

Adds 3 new multi-tenant tables:
- creative_templates
- campaign_runs
- viral_analysis_records

Revision ID: 0003_v4_flagship_prism
Revises: 0002_v3_world_class_upgrade
Create Date: 2026-12-14
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from backend.app.database import Base
from backend.app import models  # noqa: F401

revision = "0003_v4_flagship_prism"
down_revision = "0002_v3_world_class_upgrade"
branch_labels = None
depends_on = None

V4_NEW_TABLES = [
    "creative_templates",
    "campaign_runs",
    "viral_analysis_records",
]


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    for tbl_name in V4_NEW_TABLES:
        if tbl_name not in existing_tables and tbl_name in Base.metadata.tables:
            Base.metadata.tables[tbl_name].create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    for tbl_name in reversed(V4_NEW_TABLES):
        if tbl_name in existing_tables:
            op.drop_table(tbl_name)
