from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class DraftGenerateRequest(BaseModel):
    ai_consent_accepted: bool = False
    request_id: str | None = None


class DraftSectionOut(BaseModel):
    heading: str
    content: str


class AssignmentDraftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assignment_id: UUID
    analysis_id: UUID | None = None
    version: int
    provider: str
    model_name: str
    title: str
    sections_json: list[DraftSectionOut]
    content_markdown: str
    unverified_sources_note: str | None = None
    status: str
    created_at: datetime
