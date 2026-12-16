"""add user timezone and assignment_reminders table

Revision ID: 0010_user_tz_and_reminders
Revises: 0009_cleanup_claim_fields
Create Date: 2026-12-14 04:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0010_user_tz_and_reminders"
down_revision: Union[str, None] = "0009_cleanup_claim_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "timezone",
            sa.String(length=64),
            nullable=False,
            server_default="Asia/Tashkent",
        ),
    )

    op.create_table(
        "assignment_reminders",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("assignment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("reminder_type", sa.String(length=24), nullable=False),
        sa.Column("deadline_snapshot_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("triggered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("claimed_by", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assignment_id"], ["assignments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "assignment_id",
            "reminder_type",
            "deadline_snapshot_at",
            name="uq_assignment_reminder_slot",
        ),
    )
    op.create_index(
        "ix_assignment_reminders_assignment_id",
        "assignment_reminders",
        ["assignment_id"],
        unique=False,
    )
    op.create_index(
        "ix_assignment_reminders_user_id",
        "assignment_reminders",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_assignment_reminders_scheduled_for",
        "assignment_reminders",
        ["scheduled_for"],
        unique=False,
    )
    op.create_index(
        "ix_assignment_reminders_status",
        "assignment_reminders",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_assignment_reminders_status", table_name="assignment_reminders")
    op.drop_index("ix_assignment_reminders_scheduled_for", table_name="assignment_reminders")
    op.drop_index("ix_assignment_reminders_user_id", table_name="assignment_reminders")
    op.drop_index("ix_assignment_reminders_assignment_id", table_name="assignment_reminders")
    op.drop_table("assignment_reminders")
    op.drop_column("users", "timezone")
