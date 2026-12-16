"""add extraction fields to assignment_files

Revision ID: 0003_add_extraction_fields
Revises: 0002_create_assignment_files
Create Date: 2026-12-14 01:15:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003_add_extraction_fields"
down_revision: Union[str, None] = "0002_create_assignment_files"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "assignment_files",
        sa.Column(
            "extract_status",
            sa.String(length=40),
            nullable=False,
            server_default="pending",
        ),
    )
    op.add_column(
        "assignment_files",
        sa.Column("extracted_text", sa.Text(), nullable=True),
    )
    op.add_column(
        "assignment_files",
        sa.Column("page_count", sa.Integer(), nullable=True),
    )
    op.add_column(
        "assignment_files",
        sa.Column("extract_error", sa.String(length=500), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("assignment_files", "extract_error")
    op.drop_column("assignment_files", "page_count")
    op.drop_column("assignment_files", "extracted_text")
    op.drop_column("assignment_files", "extract_status")
