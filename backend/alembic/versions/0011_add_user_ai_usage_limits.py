"""add user_id, idempotency, and lease fields to ai_usage

Revision ID: 0011_user_ai_usage_limits
Revises: 0010_user_tz_and_reminders
Create Date: 2026-12-15 10:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0011_user_ai_usage_limits"
down_revision: Union[str, None] = "0010_user_tz_and_reminders"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def verify_and_backfill_ai_usage(connection: sa.Connection) -> None:
    connection.execute(
        sa.text(
            """
            UPDATE ai_usage
            SET user_id = assignments.user_id
            FROM assignments
            WHERE ai_usage.assignment_id = assignments.id
              AND ai_usage.user_id IS NULL
            """
        )
    )
    unmapped = connection.execute(
        sa.text("SELECT COUNT(*) FROM ai_usage WHERE user_id IS NULL")
    ).scalar_one()
    if unmapped and int(unmapped) > 0:
        raise RuntimeError(
            f"ai_usage jadvalida user_id ga bog‘lab bo‘lmaydigan {unmapped} ta yozuv topildi; migratsiya to‘xtatildi"
        )

    connection.execute(
        sa.text(
            """
            UPDATE ai_usage
            SET request_id = CAST(id AS VARCHAR(64)),
                request_hash = md5(CAST(id AS TEXT))
            WHERE request_id IS NULL OR request_hash IS NULL
            """
        )
    )


def upgrade() -> None:
    op.add_column("ai_usage", sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=True))
    op.add_column("ai_usage", sa.Column("request_id", sa.String(length=64), nullable=True))
    op.add_column("ai_usage", sa.Column("request_hash", sa.String(length=64), nullable=True))
    op.add_column(
        "ai_usage",
        sa.Column("result_analysis_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.add_column(
        "ai_usage",
        sa.Column("result_draft_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.add_column(
        "ai_usage",
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
    )

    conn = op.get_bind()
    verify_and_backfill_ai_usage(conn)

    op.alter_column("ai_usage", "user_id", existing_type=sa.Uuid(as_uuid=True), nullable=False)
    op.alter_column("ai_usage", "request_id", existing_type=sa.String(length=64), nullable=False)
    op.alter_column("ai_usage", "request_hash", existing_type=sa.String(length=64), nullable=False)
    op.alter_column(
        "ai_usage",
        "assignment_id",
        existing_type=sa.Uuid(as_uuid=True),
        nullable=True,
    )

    op.drop_constraint("ai_usage_assignment_id_fkey", "ai_usage", type_="foreignkey")
    op.create_foreign_key(
        "ai_usage_assignment_id_fkey",
        "ai_usage",
        "assignments",
        ["assignment_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "ai_usage_user_id_fkey",
        "ai_usage",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "ai_usage_result_analysis_id_fkey",
        "ai_usage",
        "assignment_analyses",
        ["result_analysis_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "ai_usage_result_draft_id_fkey",
        "ai_usage",
        "assignment_drafts",
        ["result_draft_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_unique_constraint(
        "uq_ai_usage_idempotency",
        "ai_usage",
        ["user_id", "operation", "request_id"],
    )
    op.create_index("ix_ai_usage_user_id", "ai_usage", ["user_id"], unique=False)
    op.create_index(
        "ix_ai_usage_user_created_at",
        "ai_usage",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index("ix_ai_usage_status", "ai_usage", ["status"], unique=False)
    op.create_index(
        "ix_ai_usage_lease_expires_at",
        "ai_usage",
        ["lease_expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_ai_usage_lease_expires_at", table_name="ai_usage")
    op.drop_index("ix_ai_usage_status", table_name="ai_usage")
    op.drop_index("ix_ai_usage_user_created_at", table_name="ai_usage")
    op.drop_index("ix_ai_usage_user_id", table_name="ai_usage")
    op.drop_constraint("uq_ai_usage_idempotency", "ai_usage", type_="unique")

    op.drop_constraint("ai_usage_result_draft_id_fkey", "ai_usage", type_="foreignkey")
    op.drop_constraint("ai_usage_result_analysis_id_fkey", "ai_usage", type_="foreignkey")
    op.drop_constraint("ai_usage_user_id_fkey", "ai_usage", type_="foreignkey")
    op.drop_constraint("ai_usage_assignment_id_fkey", "ai_usage", type_="foreignkey")
    op.create_foreign_key(
        "ai_usage_assignment_id_fkey",
        "ai_usage",
        "assignments",
        ["assignment_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.alter_column(
        "ai_usage",
        "assignment_id",
        existing_type=sa.Uuid(as_uuid=True),
        nullable=False,
    )
    op.drop_column("ai_usage", "lease_expires_at")
    op.drop_column("ai_usage", "result_draft_id")
    op.drop_column("ai_usage", "result_analysis_id")
    op.drop_column("ai_usage", "request_hash")
    op.drop_column("ai_usage", "request_id")
    op.drop_column("ai_usage", "user_id")
