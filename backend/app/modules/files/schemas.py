from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


ExtractStatus = Literal[
    "pending",
    "ready",
    "text_not_found",
    "limit_exceeded",
    "password_required",
    "failed",
]


class AssignmentFileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assignment_id: UUID
    original_name: str
    mime_type: str
    size_bytes: int
    sha256: str
    extract_status: ExtractStatus
    page_count: int | None = None
    extract_error: str | None = None
    text_preview: str | None = None
    created_at: datetime


class AssignmentFileTextOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assignment_id: UUID
    original_name: str
    extract_status: ExtractStatus
    page_count: int | None = None
    extract_error: str | None = None
    extracted_text: str | None = None
