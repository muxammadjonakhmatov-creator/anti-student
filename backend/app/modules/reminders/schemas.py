from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ReminderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assignment_id: UUID
    user_id: UUID
    reminder_type: str
    deadline_snapshot_at: datetime
    scheduled_for: datetime
    status: str
    triggered_at: datetime | None
    read_at: datetime | None
    course_name: str
    assignment_title: str


class ReminderListOut(BaseModel):
    items: list[ReminderOut]
    unread_count: int
