"""add claim fields to file_cleanup_tasks

Revision ID: 0009_cleanup_claim_fields
Revises: 0008_email_tokens_cleanup
Create Date: 2026-12-14 02:45:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0009_cleanup_claim_fields"
down_revision: Union[str, None] = "0008_email_tokens_cleanup"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "file_cleanup_tasks",
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "file_cleanup_tasks",
        sa.Column("claimed_by", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "ix_file_cleanup_tasks_claimed_at",
        "file_cleanup_tasks",
        ["claimed_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_file_cleanup_tasks_claimed_at", table_name="file_cleanup_tasks")
    op.drop_column("file_cleanup_tasks", "claimed_by")
    op.drop_column("file_cleanup_tasks", "claimed_at")
