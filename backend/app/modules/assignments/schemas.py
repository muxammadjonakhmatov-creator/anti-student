from datetime import datetime, timezone
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, field_validator

from app.modules.files.schemas import AssignmentFileOut


AssignmentStatus = Literal[
    "new",
    "analyzing",
    "needs_info",
    "ready_for_review",
    "ready",
    "draft_ready",
    "approved",
    "file_ready",
    "submitted",
]

DEFAULT_TZ = ZoneInfo("Asia/Tashkent")


def _clean_required_text(value: str, field_label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_label} bo‘sh bo‘lishi mumkin emas")
    return cleaned


def _normalize_deadline(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=DEFAULT_TZ).astimezone(timezone.utc)
    return value.astimezone(timezone.utc)


class AssignmentCreate(BaseModel):
    course_name: str
    title: str
    instructions: str | None = None
    deadline_at: datetime
    status: AssignmentStatus = "new"

    @field_validator("course_name")
    @classmethod
    def validate_course_name(cls, v: str) -> str:
        return _clean_required_text(v, "Fan nomi")

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        return _clean_required_text(v, "Topshiriq nomi")

    @field_validator("instructions")
    @classmethod
    def validate_instructions(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None

    @field_validator("deadline_at")
    @classmethod
    def validate_deadline(cls, v: datetime) -> datetime:
        return _normalize_deadline(v)


class AssignmentUpdate(BaseModel):
    course_name: str | None = None
    title: str | None = None
    instructions: str | None = None
    deadline_at: datetime | None = None
    status: AssignmentStatus | None = None

    @field_validator("course_name")
    @classmethod
    def validate_course_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return _clean_required_text(v, "Fan nomi")

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return _clean_required_text(v, "Topshiriq nomi")

    @field_validator("instructions")
    @classmethod
    def validate_instructions(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None

    @field_validator("deadline_at")
    @classmethod
    def validate_deadline(cls, v: datetime | None) -> datetime | None:
        if v is None:
            return None
        return _normalize_deadline(v)


class AssignmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    course_name: str
    title: str
    instructions: str | None = None
    deadline_at: datetime
    status: AssignmentStatus
    external_source: str | None = None
    created_at: datetime
    updated_at: datetime
    files: list[AssignmentFileOut] = []
