from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class GeneratedDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assignment_id: UUID
    draft_id: UUID
    draft_version: int
    file_name: str
    mime_type: str
    size_bytes: int
    sha256: str
    template_id: str
    created_at: datetime
