"""create generated_documents table

Revision ID: 0006_create_generated_documents
Revises: 0005_create_assignment_drafts
Create Date: 2026-12-14 01:42:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0006_create_generated_documents"
down_revision: Union[str, None] = "0005_create_assignment_drafts"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "generated_documents",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("assignment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("draft_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("draft_version", sa.Integer(), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("stored_name", sa.String(length=120), nullable=False),
        sa.Column("storage_path", sa.String(length=500), nullable=False),
        sa.Column("mime_type", sa.String(length=120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "template_id",
            sa.String(length=80),
            nullable=False,
            server_default="default_editable_v1",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assignment_id"], ["assignments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["draft_id"], ["assignment_drafts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("stored_name"),
    )
    op.create_index(
        "ix_generated_documents_assignment_id",
        "generated_documents",
        ["assignment_id"],
        unique=False,
    )
    op.create_index(
        "ix_generated_documents_draft_id",
        "generated_documents",
        ["draft_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_generated_documents_draft_id", table_name="generated_documents")
    op.drop_index("ix_generated_documents_assignment_id", table_name="generated_documents")
    op.drop_table("generated_documents")
