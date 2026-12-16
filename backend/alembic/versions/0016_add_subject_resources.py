"""add subject_resources table for HEMIS course materials

Revision ID: 0016_add_subject_resources
Revises: 0015_profile_and_auto_queue
Create Date: 2026-12-17
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0016_add_subject_resources"
down_revision: Union[str, None] = "0015_profile_and_auto_queue"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "subject_resources",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("course_name", sa.String(length=200), nullable=False),
        sa.Column("semester_code", sa.String(length=40), nullable=True),
        sa.Column("external_id", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("resource_type", sa.String(length=80), nullable=True),
        sa.Column("file_name", sa.String(length=255), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("extracted_text", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_subject_resources_user_id", "subject_resources", ["user_id"])
    op.create_index("ix_subject_resources_course_name", "subject_resources", ["course_name"])
    op.create_index(
        "uq_subject_resources_user_ext",
        "subject_resources",
        ["user_id", "external_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_subject_resources_user_ext", table_name="subject_resources")
    op.drop_index("ix_subject_resources_course_name", table_name="subject_resources")
    op.drop_index("ix_subject_resources_user_id", table_name="subject_resources")
    op.drop_table("subject_resources")
