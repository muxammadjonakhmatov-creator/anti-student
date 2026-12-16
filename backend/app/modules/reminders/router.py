from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import get_current_user, verify_csrf_and_origin
from app.modules.auth.models import User
from app.modules.reminders.schemas import ReminderListOut, ReminderOut
from app.modules.reminders.service import list_user_reminders, mark_reminder_read

router = APIRouter(prefix="/api/v1/reminders", tags=["reminders"])


@router.get("", response_model=ReminderListOut)
def get_reminders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReminderListOut:
    return list_user_reminders(db, current_user.id)


@router.post(
    "/{reminder_id}/read",
    response_model=ReminderOut,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def read_reminder(
    reminder_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReminderOut:
    return mark_reminder_read(db, reminder_id=reminder_id, user_id=current_user.id)
