import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Assignment(Base):
    __tablename__ = "assignments"
    __table_args__ = (
        Index(
            "uq_assignments_user_external",
            "user_id",
            "external_source",
            "external_id",
            unique=True,
            postgresql_where=text(
                "external_source IS NOT NULL AND external_id IS NOT NULL"
            ),
            sqlite_where=text(
                "external_source IS NOT NULL AND external_id IS NOT NULL"
            ),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    course_name: Mapped[str] = mapped_column(String(200), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    deadline_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="new")
    external_source: Mapped[str | None] = mapped_column(String(40), nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )

    owner = relationship("User", back_populates="assignments")
    files: Mapped[list["AssignmentFile"]] = relationship(
        "AssignmentFile",
        back_populates="assignment",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="AssignmentFile.created_at.desc()",
    )
    analyses: Mapped[list["AssignmentAnalysis"]] = relationship(
        "AssignmentAnalysis",
        back_populates="assignment",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="AssignmentAnalysis.created_at.desc()",
    )
    clarifications: Mapped[list["ClarificationItem"]] = relationship(
        "ClarificationItem",
        back_populates="assignment",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ClarificationItem.asked_at.asc()",
    )
    drafts: Mapped[list["AssignmentDraft"]] = relationship(
        "AssignmentDraft",
        back_populates="assignment",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="AssignmentDraft.version.desc()",
    )
    generated_documents: Mapped[list["GeneratedDocument"]] = relationship(
        "GeneratedDocument",
        back_populates="assignment",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="GeneratedDocument.created_at.desc()",
    )
    reminders: Mapped[list["AssignmentReminder"]] = relationship(
        "AssignmentReminder",
        back_populates="assignment",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="AssignmentReminder.scheduled_for.asc()",
    )
