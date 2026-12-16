"""create assignment_drafts table

Revision ID: 0005_create_assignment_drafts
Revises: 0004_add_ai_analysis_and_usage
Create Date: 2026-12-14 01:36:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0005_create_assignment_drafts"
down_revision: Union[str, None] = "0004_add_ai_analysis_and_usage"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "assignment_drafts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("assignment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("analysis_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("model_name", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("sections_json", sa.JSON(), nullable=False),
        sa.Column("content_markdown", sa.Text(), nullable=False),
        sa.Column("unverified_sources_note", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="draft_ready"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assignment_id"], ["assignments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["analysis_id"], ["assignment_analyses.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("assignment_id", "version", name="uq_assignment_drafts_version"),
    )
    op.create_index(
        "ix_assignment_drafts_assignment_id",
        "assignment_drafts",
        ["assignment_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_assignment_drafts_assignment_id", table_name="assignment_drafts")
    op.drop_table("assignment_drafts")
