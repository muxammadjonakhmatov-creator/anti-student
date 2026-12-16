"""add external_source and external_id to assignments

Revision ID: 0012_assignment_external_source
Revises: 0011_user_ai_usage_limits
Create Date: 2026-12-16 02:10:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0012_assignment_external_source"
down_revision: Union[str, None] = "0011_user_ai_usage_limits"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "assignments",
        sa.Column("external_source", sa.String(length=40), nullable=True),
    )
    op.add_column(
        "assignments",
        sa.Column("external_id", sa.String(length=100), nullable=True),
    )
    op.create_index(
        "uq_assignments_user_external",
        "assignments",
        ["user_id", "external_source", "external_id"],
        unique=True,
        postgresql_where=sa.text(
            "external_source IS NOT NULL AND external_id IS NOT NULL"
        ),
        sqlite_where=sa.text(
            "external_source IS NOT NULL AND external_id IS NOT NULL"
        ),
    )


def downgrade() -> None:
    op.drop_index("uq_assignments_user_external", table_name="assignments")
    op.drop_column("assignments", "external_id")
    op.drop_column("assignments", "external_source")
