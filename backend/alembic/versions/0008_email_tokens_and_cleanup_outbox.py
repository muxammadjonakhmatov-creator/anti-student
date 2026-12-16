"""add email_verified_at, auth_action_tokens and file_cleanup_tasks

Revision ID: 0008_email_tokens_cleanup
Revises: 0007_add_auth_and_owner
Create Date: 2026-12-14 02:30:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0008_email_tokens_cleanup"
down_revision: Union[str, None] = "0007_add_auth_and_owner"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    # Mavjud faol foydalanuvchilarning ishlaydigan holatini buzmaslik uchun ularni tasdiqlangan deb belgilash
    op.execute(
        sa.text(
            "UPDATE users SET email_verified_at = created_at "
            "WHERE is_active = true AND email_verified_at IS NULL"
        )
    )

    op.create_table(
        "auth_action_tokens",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("purpose", sa.String(length=32), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_auth_action_tokens_user_id", "auth_action_tokens", ["user_id"], unique=False)
    op.create_index("ix_auth_action_tokens_purpose", "auth_action_tokens", ["purpose"], unique=False)
    op.create_index("ix_auth_action_tokens_token_hash", "auth_action_tokens", ["token_hash"], unique=True)
    op.create_index("ix_auth_action_tokens_expires_at", "auth_action_tokens", ["expires_at"], unique=False)

    op.create_table(
        "file_cleanup_tasks",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("storage_path", sa.String(length=500), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_file_cleanup_tasks_next_retry_at",
        "file_cleanup_tasks",
        ["next_retry_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_file_cleanup_tasks_next_retry_at", table_name="file_cleanup_tasks")
    op.drop_table("file_cleanup_tasks")

    op.drop_index("ix_auth_action_tokens_expires_at", table_name="auth_action_tokens")
    op.drop_index("ix_auth_action_tokens_token_hash", table_name="auth_action_tokens")
    op.drop_index("ix_auth_action_tokens_purpose", table_name="auth_action_tokens")
    op.drop_index("ix_auth_action_tokens_user_id", table_name="auth_action_tokens")
    op.drop_table("auth_action_tokens")

    op.drop_column("users", "email_verified_at")
