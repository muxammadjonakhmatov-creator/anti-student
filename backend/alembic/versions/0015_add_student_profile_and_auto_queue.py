"""add student profile fields, hemis auto queue settings, and assignment prep progress

Revision ID: 0015_profile_and_auto_queue
Revises: 0014_add_billing_tables
Create Date: 2026-12-17
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0015_profile_and_auto_queue"
down_revision: Union[str, None] = "0014_add_billing_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("avatar_data_url", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("student_id_number", sa.String(length=64), nullable=True))
    op.add_column("users", sa.Column("university_name", sa.String(length=255), nullable=True))
    op.add_column("users", sa.Column("course_year", sa.String(length=64), nullable=True))
    op.add_column("users", sa.Column("major_name", sa.String(length=255), nullable=True))
    op.add_column("users", sa.Column("gpa_score", sa.String(length=32), nullable=True))

    op.add_column(
        "hemis_connections",
        sa.Column("auto_prepare_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "hemis_connections",
        sa.Column("auto_upload_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )

    op.add_column(
        "assignments",
        sa.Column("prep_progress", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("assignments", sa.Column("prep_stage", sa.String(length=200), nullable=True))
    op.add_column("assignments", sa.Column("prep_error", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("assignments", "prep_error")
    op.drop_column("assignments", "prep_stage")
    op.drop_column("assignments", "prep_progress")

    op.drop_column("hemis_connections", "auto_upload_enabled")
    op.drop_column("hemis_connections", "auto_prepare_enabled")

    op.drop_column("users", "gpa_score")
    op.drop_column("users", "major_name")
    op.drop_column("users", "course_year")
    op.drop_column("users", "university_name")
    op.drop_column("users", "student_id_number")
    op.drop_column("users", "avatar_data_url")
