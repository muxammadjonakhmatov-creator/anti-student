from collections.abc import Callable
from datetime import datetime, timedelta, timezone
import uuid
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload

from app.modules.assignments.models import Assignment
from app.modules.reminders.models import AssignmentReminder
from app.modules.reminders.schemas import ReminderListOut, ReminderOut


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def sync_assignment_reminders(
    db: Session,
    assignment: Assignment,
    now_fn: Callable[[], datetime] = utc_now,
) -> None:
    """
    Topshiriq yaratilishi/yangilanishi bilan bitta DB tranzaksiyasida eslatmalarni
    rejalashtiradi, bekor qiladi yoki cancelled yozuvlarni qayta faollashtiradi.
    commit() chaqirmaydi — tashqi tranzaksiya bilan yakunlanadi.
    """
    now = ensure_utc(now_fn())
    deadline = ensure_utc(assignment.deadline_at)

    existing_rows = list(
        db.scalars(
            select(AssignmentReminder).where(
                AssignmentReminder.assignment_id == assignment.id
            )
        ).all()
    )

    is_closed = assignment.status == "submitted" or deadline <= now
    for row in existing_rows:
        if row.status == "pending" and (
            is_closed or ensure_utc(row.deadline_snapshot_at) != deadline
        ):
            row.status = "cancelled"

    if is_closed:
        return

    slot_24h = deadline - timedelta(hours=24)
    slot_3h = deadline - timedelta(hours=3)

    if slot_24h > now:
        desired_slots = [("before_24h", slot_24h), ("before_3h", slot_3h)]
    elif slot_3h > now:
        desired_slots = [("before_24h", now), ("before_3h", slot_3h)]
    else:
        # 3 soatdan kam qolgan: o'tib ketgan 24h va 3h birvarakayiga emas, eng yaqin 3h yuboriladi
        desired_slots = [("before_3h", now)]

    by_key = {
        (row.reminder_type, ensure_utc(row.deadline_snapshot_at)): row
        for row in existing_rows
    }

    for rtype, sched_at in desired_slots:
        existing = by_key.get((rtype, deadline))
        if existing is None:
            db.add(
                AssignmentReminder(
                    assignment_id=assignment.id,
                    user_id=assignment.user_id,
                    reminder_type=rtype,
                    deadline_snapshot_at=deadline,
                    scheduled_for=sched_at,
                    status="pending",
                )
            )
        elif existing.status == "cancelled":
            # Eski sanaga qaytganda unique constraint bilan to'qnashmaslik uchun qayta faollashtirish
            existing.user_id = assignment.user_id
            existing.scheduled_for = sched_at
            existing.status = "pending"
            existing.triggered_at = None
            existing.read_at = None
            existing.claimed_by = None


def process_due_reminders(
    db: Session,
    now_fn: Callable[[], datetime] = utc_now,
    worker_id: str | None = None,
    limit: int = 100,
) -> int:
    """
    Vaqti kelgan (scheduled_for <= now) pending eslatmalarni atomik claim qilib
    triggered holatiga o'tkazadi. Bir nechta worker dublikat yaratmaydi.
    """
    now = ensure_utc(now_fn())
    active_worker = worker_id or uuid.uuid4().hex[:16]

    candidate_ids = list(
        db.scalars(
            select(AssignmentReminder.id)
            .join(Assignment, Assignment.id == AssignmentReminder.assignment_id)
            .where(
                AssignmentReminder.status == "pending",
                AssignmentReminder.scheduled_for <= now,
                Assignment.status != "submitted",
                AssignmentReminder.user_id == Assignment.user_id,
            )
            .order_by(AssignmentReminder.scheduled_for.asc())
            .limit(limit)
        ).all()
    )

    triggered_count = 0
    for rid in candidate_ids:
        res = db.execute(
            update(AssignmentReminder)
            .where(
                AssignmentReminder.id == rid,
                AssignmentReminder.status == "pending",
                AssignmentReminder.scheduled_for <= now,
            )
            .values(
                status="triggered",
                triggered_at=now,
                claimed_by=active_worker,
            )
        )
        if res.rowcount == 1:
            triggered_count += 1

    if candidate_ids:
        db.commit()
    return triggered_count


def _to_reminder_out(row: AssignmentReminder) -> ReminderOut:
    return ReminderOut(
        id=row.id,
        assignment_id=row.assignment_id,
        user_id=row.user_id,
        reminder_type=row.reminder_type,
        deadline_snapshot_at=row.deadline_snapshot_at,
        scheduled_for=row.scheduled_for,
        status=row.status,
        triggered_at=row.triggered_at,
        read_at=row.read_at,
        course_name=row.assignment.course_name,
        assignment_title=row.assignment.title,
    )


def list_user_reminders(db: Session, user_id: UUID) -> ReminderListOut:
    rows = list(
        db.scalars(
            select(AssignmentReminder)
            .options(joinedload(AssignmentReminder.assignment))
            .join(Assignment, Assignment.id == AssignmentReminder.assignment_id)
            .where(
                AssignmentReminder.user_id == user_id,
                Assignment.user_id == user_id,
                AssignmentReminder.status.in_(("triggered", "read")),
            )
            .order_by(AssignmentReminder.triggered_at.desc())
            .limit(50)
        ).all()
    )
    items = [_to_reminder_out(r) for r in rows]
    unread_count = sum(1 for r in rows if r.status == "triggered")
    return ReminderListOut(items=items, unread_count=unread_count)


def mark_reminder_read(
    db: Session,
    reminder_id: UUID,
    user_id: UUID,
    now_fn: Callable[[], datetime] = utc_now,
) -> ReminderOut:
    row = db.scalars(
        select(AssignmentReminder)
        .options(joinedload(AssignmentReminder.assignment))
        .where(AssignmentReminder.id == reminder_id)
    ).first()

    if (
        row is None
        or row.user_id != user_id
        or row.assignment is None
        or row.assignment.user_id != user_id
        or row.status not in ("triggered", "read")
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Eslatma topilmadi",
        )

    if row.status == "triggered":
        row.status = "read"
        row.read_at = ensure_utc(now_fn())
        db.commit()
        db.refresh(row)

    return _to_reminder_out(row)
