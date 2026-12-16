"""create assignment_files table

Revision ID: 0002_create_assignment_files
Revises: 0001_create_assignments
Create Date: 2026-12-14 01:05:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_create_assignment_files"
down_revision: Union[str, None] = "0001_create_assignments"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "assignment_files",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("assignment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("original_name", sa.String(length=255), nullable=False),
        sa.Column("stored_name", sa.String(length=120), nullable=False),
        sa.Column("storage_path", sa.String(length=500), nullable=False),
        sa.Column("mime_type", sa.String(length=120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assignment_id"], ["assignments.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("stored_name"),
    )
    op.create_index(
        "ix_assignment_files_assignment_id",
        "assignment_files",
        ["assignment_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_assignment_files_assignment_id", table_name="assignment_files")
    op.drop_table("assignment_files")
