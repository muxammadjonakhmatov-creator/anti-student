"""add auth, sessions, rate limits and assignment owner

Revision ID: 0007_add_auth_and_owner
Revises: 0006_create_generated_documents
Create Date: 2026-12-14 02:00:00
"""
from datetime import datetime, timezone
from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa


revision: str = "0007_add_auth_and_owner"
down_revision: Union[str, None] = "0006_create_generated_documents"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LEGACY_EMAIL = "legacy-archive@hemis-yordamchi.local"
LEGACY_USER_ID = uuid.uuid5(uuid.NAMESPACE_DNS, LEGACY_EMAIL)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "user_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"], unique=False)
    op.create_index("ix_user_sessions_token_hash", "user_sessions", ["token_hash"], unique=True)
    op.create_index("ix_user_sessions_expires_at", "user_sessions", ["expires_at"], unique=False)

    op.create_table(
        "auth_rate_limits",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("scope_key", sa.String(length=128), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("blocked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("scope_key"),
    )
    op.create_index("ix_auth_rate_limits_scope_key", "auth_rate_limits", ["scope_key"], unique=True)

    # 1-bosqich: user_id ustunini avval nullable=True qilib qo'shish
    op.add_column(
        "assignments",
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=True),
    )

    # 2-bosqich: mavjud egasiz yozuvlarni deterministik arxiv egasiga bog'lash (.env'siz)
    bind = op.get_bind()
    orphan_count = bind.execute(
        sa.text("SELECT COUNT(*) FROM assignments WHERE user_id IS NULL")
    ).scalar()
    if orphan_count and orphan_count > 0:
        now = datetime.now(timezone.utc)
        existing_legacy = bind.execute(
            sa.text("SELECT id FROM users WHERE email = :email"),
            {"email": LEGACY_EMAIL},
        ).scalar()
        legacy_id = existing_legacy or LEGACY_USER_ID
        if existing_legacy is None:
            bind.execute(
                sa.text(
                    "INSERT INTO users (id, email, full_name, password_hash, is_active, created_at, updated_at) "
                    "VALUES (:id, :email, :full_name, :password_hash, :is_active, :created_at, :updated_at)"
                ),
                {
                    "id": legacy_id,
                    "email": LEGACY_EMAIL,
                    "full_name": "Arxiv (migratsiya)",
                    "password_hash": "!LOCKED_LEGACY_ACCOUNT",
                    "is_active": False,
                    "created_at": now,
                    "updated_at": now,
                },
            )
        bind.execute(
            sa.text("UPDATE assignments SET user_id = :uid WHERE user_id IS NULL"),
            {"uid": legacy_id},
        )

    # 3-bosqich: NOT NULL, ForeignKey va indeksni o'rnatish
    op.alter_column("assignments", "user_id", nullable=False)
    op.create_foreign_key(
        "fk_assignments_user_id_users",
        "assignments",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index("ix_assignments_user_id", "assignments", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_assignments_user_id", table_name="assignments")
    op.drop_constraint("fk_assignments_user_id_users", "assignments", type_="foreignkey")
    op.drop_column("assignments", "user_id")

    op.drop_index("ix_auth_rate_limits_scope_key", table_name="auth_rate_limits")
    op.drop_table("auth_rate_limits")

    op.drop_index("ix_user_sessions_expires_at", table_name="user_sessions")
    op.drop_index("ix_user_sessions_token_hash", table_name="user_sessions")
    op.drop_index("ix_user_sessions_user_id", table_name="user_sessions")
    op.drop_table("user_sessions")

    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
