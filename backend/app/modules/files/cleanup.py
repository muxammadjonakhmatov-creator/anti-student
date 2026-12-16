from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
import uuid

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.auth.models import FileCleanupTask


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def unlink_private_file_strict(
    storage_path: str,
    upload_dir: str | None = None,
) -> None:
    """
    Faylni o‘chirishdan oldin resolve() qilingan manzil PRIVATE_UPLOAD_DIR
    ichida ekanligini tekshiradi. Fayl allaqachon yo‘q bo‘lsa muvaffaqiyat deb hisoblaydi.
    """
    base_dir = Path(upload_dir or settings.private_upload_dir).resolve()
    target = Path(storage_path).resolve()
    if not target.is_relative_to(base_dir):
        raise ValueError("Ruxsat etilmagan fayl yo‘li: PRIVATE_UPLOAD_DIR tashqarisida")
    if not target.exists():
        return
    if target.is_file():
        target.unlink()


def enqueue_file_cleanups(db: Session, storage_paths: list[str]) -> None:
    """
    Foydalanuvchi, topshiriq yoki fayl o‘chirilishidan oldin barcha jismoniy
    fayl yo‘llarini bir xil DB tranzaksiyada outbox jadvaliga yozadi.
    """
    now = utc_now()
    for path in storage_paths:
        if path:
            db.add(FileCleanupTask(storage_path=path, next_retry_at=now))


def claim_pending_file_cleanups(
    db: Session,
    worker_id: str,
    limit: int = 50,
    lease_seconds: int = 300,
) -> list[FileCleanupTask]:
    """
    Bir nechta worker bir task’ni parallel bajarmasligi uchun shartli UPDATE
    orqali vazifalarni atomik claim/lock qiladi.
    """
    now = utc_now()
    stale_before = now - timedelta(seconds=lease_seconds)

    candidate_ids = list(
        db.scalars(
            select(FileCleanupTask.id)
            .where(
                FileCleanupTask.next_retry_at <= now,
                or_(
                    FileCleanupTask.claimed_at.is_(None),
                    FileCleanupTask.claimed_at < stale_before,
                ),
            )
            .order_by(FileCleanupTask.next_retry_at.asc())
            .limit(limit)
        ).all()
    )

    claimed_ids: list[uuid.UUID] = []
    for task_id in candidate_ids:
        res = db.execute(
            update(FileCleanupTask)
            .where(
                FileCleanupTask.id == task_id,
                FileCleanupTask.next_retry_at <= now,
                or_(
                    FileCleanupTask.claimed_at.is_(None),
                    FileCleanupTask.claimed_at < stale_before,
                ),
            )
            .values(claimed_at=now, claimed_by=worker_id)
        )
        if res.rowcount == 1:
            claimed_ids.append(task_id)

    db.commit()
    if not claimed_ids:
        return []

    return list(
        db.scalars(
            select(FileCleanupTask).where(
                FileCleanupTask.id.in_(claimed_ids),
                FileCleanupTask.claimed_by == worker_id,
            )
        ).all()
    )


def process_pending_file_cleanups(
    db: Session,
    limit: int = 50,
    delete_fn: Callable[[str], None] = unlink_private_file_strict,
    worker_id: str | None = None,
) -> int:
    """
    Atomik claim qilingan outbox fayllarini diskdan o‘chiradi.
    Xato bo‘lsa lock’ni bo‘shatib, exponential backoff bilan keyingi urinishga qoldiradi.
    """
    active_worker = worker_id or uuid.uuid4().hex[:16]
    claimed_tasks = claim_pending_file_cleanups(db, worker_id=active_worker, limit=limit)
    if not claimed_tasks:
        return 0

    now = utc_now()
    cleaned_count = 0
    for task in claimed_tasks:
        try:
            delete_fn(task.storage_path)
            db.delete(task)
            cleaned_count += 1
        except Exception as exc:
            task.attempts += 1
            task.last_error = f"{type(exc).__name__}"[:500]
            backoff_seconds = min(3600, 30 * (2 ** min(task.attempts, 7)))
            task.next_retry_at = now + timedelta(seconds=backoff_seconds)
            task.claimed_at = None
            task.claimed_by = None

    db.commit()
    return cleaned_count
