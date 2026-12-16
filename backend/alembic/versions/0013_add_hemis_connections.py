"""add hemis_connections table for background auto-sync

Revision ID: 0013_add_hemis_connections
Revises: 0012_assignment_external_source
Create Date: 2026-12-16 10:15:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0013_add_hemis_connections"
down_revision: Union[str, None] = "0012_assignment_external_source"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "hemis_connections",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("base_url", sa.String(length=255), nullable=False),
        sa.Column("hemis_login", sa.String(length=100), nullable=False),
        sa.Column("encrypted_token", sa.Text(), nullable=False),
        sa.Column("auto_sync_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("sync_interval_minutes", sa.Integer(), nullable=False, server_default=sa.text("60")),
        sa.Column("skip_submitted", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("sync_status", sa.String(length=40), nullable=False, server_default=sa.text("'active'")),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_hemis_connections_next_sync_at", "hemis_connections", ["next_sync_at"])


def downgrade() -> None:
    op.drop_index("ix_hemis_connections_next_sync_at", table_name="hemis_connections")
    op.drop_table("hemis_connections")
