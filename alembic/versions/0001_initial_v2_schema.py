"""Initial OmniMedia Studio v2.0 multi-tenant schema.

Revision ID: 0001_initial_v2
Revises:
Create Date: 2026-12-13
"""
from __future__ import annotations

from alembic import op
from backend.app.database import Base
from backend.app import models  # noqa: F401

revision = "0001_initial_v2"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
