from pathlib import Path
import hashlib
import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.modules.assignments.models import Assignment
from app.modules.documents.models import GeneratedDocument
from app.modules.auth.models import User
from app.modules.extraction.service import extract_text_from_file
from app.modules.files.models import AssignmentFile
from app.modules.files.service import save_private_file, validate_file_content
from app.modules.hemis.client import HemisClient, HemisTokenExpiredError
from app.modules.hemis.crypto import decrypt_hemis_token, encrypt_hemis_token
from app.modules.hemis.models import HemisConnection
from app.modules.hemis.schemas import (
    HemisConnectionOut,
    HemisConnectionUpdate,
    HemisSyncRequest,
    HemisSyncResponse,
    HemisUploadResponse,
)
from app.modules.reminders.service import sync_assignment_reminders

logger = logging.getLogger("hemis.sync")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _is_task_submitted(task: dict) -> bool:
    status_obj = task.get("taskStatus")
    if not isinstance(status_obj, dict):
        return False
    code = str(status_obj.get("code") or "").strip()
    name = str(status_obj.get("name") or "").strip().lower()
    return code == "12" or "topshirdi" in name or "baholandi" in name


def _parse_deadline(raw_deadline: object) -> datetime:
    if isinstance(raw_deadline, (int, float)) and raw_deadline > 0:
        return datetime.fromtimestamp(float(raw_deadline), tz=timezone.utc)
    if isinstance(raw_deadline, str) and raw_deadline.strip().isdigit():
        return datetime.fromtimestamp(float(raw_deadline.strip()), tz=timezone.utc)
    return _utc_now() + timedelta(days=7)


def _build_instructions(task: dict) -> str | None:
    parts: list[str] = []
    comment = str(task.get("comment") or "").strip()
    title = str(task.get("name") or "").strip()
    if comment and comment != title:
        parts.append(comment)

    meta: list[str] = []
    task_type = task.get("taskType")
    if isinstance(task_type, dict) and task_type.get("name"):
        meta.append(f"Turi: {task_type['name']}")
    training_type = task.get("trainingType")
    if isinstance(training_type, dict) and training_type.get("name"):
        meta.append(f"Mashg‘ulot: {training_type['name']}")
    max_ball = task.get("max_ball")
    if max_ball is not None:
        meta.append(f"Maksimal ball: {max_ball}")
    employee = task.get("employee")
    if isinstance(employee, dict) and employee.get("name"):
        meta.append(f"O‘qituvchi: {employee['name']}")

    if meta:
        parts.append(" | ".join(meta))
    text = "\n\n".join(parts).strip()
    return text or None


async def _sync_with_token(
    db: Session,
    user_id: UUID,
    client: HemisClient,
    token: str,
    skip_submitted: bool,
) -> tuple[list[str], int, int, int, int, int]:
    semesters = await client.fetch_semesters(token)
    if not semesters:
        semesters = ["11"]

    all_tasks: list[dict] = []
    seen_task_ids: set[str] = set()
    for sem in semesters:
        tasks = await client.fetch_tasks(token, sem)
        for task in tasks:
            tid = str(task.get("id") or "").strip()
            if tid and tid not in seen_task_ids:
                seen_task_ids.add(tid)
                all_tasks.append(task)

    downloaded_files: dict[str, list[tuple[str, bytes]]] = {}
    skipped_files_count = 0
    for task in all_tasks:
        tid = str(task.get("id") or "").strip()
        if not tid:
            continue
        is_submitted = _is_task_submitted(task)
        if skip_submitted and is_submitted:
            continue
        raw_files = task.get("files")
        if not isinstance(raw_files, list) or not raw_files:
            continue
        task_downloads: list[tuple[str, bytes]] = []
        for fobj in raw_files:
            if not isinstance(fobj, dict):
                continue
            fname = str(fobj.get("name") or "").strip()
            furl = str(fobj.get("url") or "").strip()
            if not fname or not furl:
                skipped_files_count += 1
                continue
            lower_name = fname.lower()
            if not (lower_name.endswith(".pdf") or lower_name.endswith(".docx")):
                skipped_files_count += 1
                continue
            content = await client.download_file(furl, token)
            if content is None:
                skipped_files_count += 1
                continue
            task_downloads.append((fname, content))
        if task_downloads:
            downloaded_files[tid] = task_downloads

    existing_stmt = (
        select(Assignment)
        .options(selectinload(Assignment.files))
        .where(
            Assignment.user_id == user_id,
            Assignment.external_source == "hemis",
        )
    )
    existing_by_ext_id = {
        a.external_id: a
        for a in db.scalars(existing_stmt).all()
        if a.external_id
    }

    created_count = 0
    updated_count = 0
    skipped_submitted_count = 0
    files_imported_count = 0

    for task in all_tasks:
        tid = str(task.get("id") or "").strip()
        if not tid:
            continue

        is_submitted = _is_task_submitted(task)
        existing = existing_by_ext_id.get(tid)

        if skip_submitted and is_submitted and existing is None:
            skipped_submitted_count += 1
            continue

        subject_obj = task.get("subject") if isinstance(task.get("subject"), dict) else {}
        course_name = str(subject_obj.get("name") or "HEMIS fani").strip()[:200]
        title = str(task.get("name") or "HEMIS topshirig‘i").strip()[:300]
        instructions = _build_instructions(task)
        deadline_at = _parse_deadline(task.get("deadline"))

        if existing is None:
            item = Assignment(
                user_id=user_id,
                course_name=course_name,
                title=title,
                instructions=instructions,
                deadline_at=deadline_at,
                status="submitted" if is_submitted else "new",
                external_source="hemis",
                external_id=tid,
            )
            db.add(item)
            db.flush()
            sync_assignment_reminders(db, item)
            existing_by_ext_id[tid] = item
            created_count += 1
            target_assignment = item
            existing_hashes: set[str] = set()
        else:
            changed = False
            if existing.course_name != course_name:
                existing.course_name = course_name
                changed = True
            if existing.title != title:
                existing.title = title
                changed = True
            if instructions and existing.instructions != instructions:
                existing.instructions = instructions
                changed = True
            if existing.deadline_at != deadline_at:
                existing.deadline_at = deadline_at
                changed = True
            if is_submitted and existing.status != "submitted":
                existing.status = "submitted"
                changed = True
            if changed:
                db.flush()
                sync_assignment_reminders(db, existing)
                updated_count += 1
            target_assignment = existing
            existing_hashes = {f.sha256 for f in existing.files if f.sha256}

        for fname, content in downloaded_files.get(tid, []):
            file_hash = hashlib.sha256(content).hexdigest()
            if file_hash in existing_hashes:
                continue
            try:
                sanitized_name, ext, canonical_mime = validate_file_content(
                    filename=fname,
                    content_type=None,
                    content=content,
                )
            except HTTPException:
                skipped_files_count += 1
                continue

            stored_name, storage_path, sha256 = save_private_file(content=content, ext=ext)
            extraction = extract_text_from_file(storage_path, canonical_mime)
            file_record = AssignmentFile(
                assignment_id=target_assignment.id,
                original_name=sanitized_name,
                stored_name=stored_name,
                storage_path=storage_path,
                mime_type=canonical_mime,
                size_bytes=len(content),
                sha256=sha256,
                extract_status=extraction.extract_status,
                extracted_text=extraction.extracted_text,
                page_count=extraction.page_count,
                extract_error=extraction.extract_error,
            )
            db.add(file_record)
            existing_hashes.add(sha256)
            files_imported_count += 1

    return (
        semesters,
        created_count,
        updated_count,
        skipped_submitted_count,
        files_imported_count,
        skipped_files_count,
    )


def get_hemis_connection(db: Session, user_id: UUID) -> HemisConnectionOut:
    conn = db.scalars(
        select(HemisConnection).where(HemisConnection.user_id == user_id)
    ).first()
    if conn is None:
        return HemisConnectionOut(connected=False)
    return HemisConnectionOut(
        connected=True,
        base_url=conn.base_url,
        hemis_login=conn.hemis_login,
        auto_sync_enabled=conn.auto_sync_enabled,
        sync_interval_minutes=conn.sync_interval_minutes,
        skip_submitted=conn.skip_submitted,
        sync_status=conn.sync_status,
        last_error=conn.last_error,
        last_synced_at=conn.last_synced_at,
        next_sync_at=conn.next_sync_at,
    )


def update_hemis_connection(
    db: Session,
    user_id: UUID,
    payload: HemisConnectionUpdate,
) -> HemisConnectionOut:
    conn = db.scalars(
        select(HemisConnection).where(HemisConnection.user_id == user_id)
    ).first()
    if conn is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Avval HEMIS akkauntingizni ulang.",
        )

    if payload.auto_sync_enabled is not None:
        conn.auto_sync_enabled = payload.auto_sync_enabled
    if payload.sync_interval_minutes is not None:
        conn.sync_interval_minutes = payload.sync_interval_minutes
    if payload.skip_submitted is not None:
        conn.skip_submitted = payload.skip_submitted

    if conn.auto_sync_enabled and conn.sync_status == "active":
        conn.next_sync_at = _utc_now() + timedelta(minutes=conn.sync_interval_minutes)

    db.commit()
    db.refresh(conn)
    return get_hemis_connection(db, user_id)


def delete_hemis_connection(db: Session, user_id: UUID) -> None:
    conn = db.scalars(
        select(HemisConnection).where(HemisConnection.user_id == user_id)
    ).first()
    if conn is not None:
        db.delete(conn)
        db.commit()


async def sync_hemis_tasks(
    db: Session,
    user: User,
    payload: HemisSyncRequest,
) -> HemisSyncResponse:
    conn = db.scalars(
        select(HemisConnection).where(HemisConnection.user_id == user.id)
    ).first()

    used_saved_token = False
    if payload.login and payload.password:
        client = HemisClient(payload.base_url)
        token = await client.login(payload.login, payload.password)
    else:
        if conn is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="HEMIS login va parolini kiriting.",
            )
        token = decrypt_hemis_token(conn.encrypted_token) or ""
        if not token:
            conn.sync_status = "token_expired"
            conn.last_error = "HEMIS sessiyasi yaroqsiz. Qayta ulaning."
            db.commit()
            raise HemisTokenExpiredError()
        client = HemisClient(conn.base_url)
        used_saved_token = True

    try:
        (
            semesters,
            created_count,
            updated_count,
            skipped_submitted_count,
            files_imported_count,
            skipped_files_count,
        ) = await _sync_with_token(
            db=db,
            user_id=user.id,
            client=client,
            token=token,
            skip_submitted=payload.skip_submitted,
        )
    except HemisTokenExpiredError:
        if conn is not None:
            conn.sync_status = "token_expired"
            conn.last_error = "HEMIS sessiyasi tugadi. Qayta ulaning."
            db.commit()
        raise

    now = _utc_now()
    auto_sync_enabled = False
    if not used_saved_token and payload.enable_auto_sync and payload.login:
        encrypted = encrypt_hemis_token(token)
        if conn is None:
            conn = HemisConnection(
                user_id=user.id,
                base_url=client.base_url,
                hemis_login=payload.login,
                encrypted_token=encrypted,
                auto_sync_enabled=True,
                sync_interval_minutes=payload.sync_interval_minutes,
                skip_submitted=payload.skip_submitted,
                sync_status="active",
                last_error=None,
                last_synced_at=now,
                next_sync_at=now + timedelta(minutes=payload.sync_interval_minutes),
            )
            db.add(conn)
        else:
            conn.base_url = client.base_url
            conn.hemis_login = payload.login
            conn.encrypted_token = encrypted
            conn.auto_sync_enabled = True
            conn.sync_interval_minutes = payload.sync_interval_minutes
            conn.skip_submitted = payload.skip_submitted
            conn.sync_status = "active"
            conn.last_error = None
            conn.last_synced_at = now
            conn.next_sync_at = now + timedelta(minutes=payload.sync_interval_minutes)
        auto_sync_enabled = True
    elif conn is not None:
        conn.last_synced_at = now
        conn.sync_status = "active"
        conn.last_error = None
        if conn.auto_sync_enabled:
            conn.next_sync_at = now + timedelta(minutes=conn.sync_interval_minutes)
        auto_sync_enabled = conn.auto_sync_enabled

    db.commit()

    return HemisSyncResponse(
        base_url=client.base_url,
        semesters_checked=semesters,
        created_count=created_count,
        updated_count=updated_count,
        skipped_submitted_count=skipped_submitted_count,
        files_imported_count=files_imported_count,
        skipped_files_count=skipped_files_count,
        auto_sync_enabled=auto_sync_enabled,
    )


async def process_due_hemis_syncs(db: Session, limit: int = 5) -> int:
    now = _utc_now()
    due_connections = list(
        db.scalars(
            select(HemisConnection)
            .where(
                HemisConnection.auto_sync_enabled.is_(True),
                HemisConnection.sync_status == "active",
                (HemisConnection.next_sync_at.is_(None))
                | (HemisConnection.next_sync_at <= now),
            )
            .order_by(HemisConnection.next_sync_at.asc())
            .limit(limit)
        ).all()
    )
    if not due_connections:
        return 0

    synced = 0
    for conn in due_connections:
        # Reserve next window before network call to avoid overlapping ticks
        conn.next_sync_at = now + timedelta(minutes=max(15, conn.sync_interval_minutes))
        db.commit()

        token = decrypt_hemis_token(conn.encrypted_token)
        if not token:
            conn.sync_status = "token_expired"
            conn.last_error = "Saqlangan HEMIS tokeni yaroqsiz. Qayta ulaning."
            db.commit()
            continue

        try:
            client = HemisClient(conn.base_url)
            await _sync_with_token(
                db=db,
                user_id=conn.user_id,
                client=client,
                token=token,
                skip_submitted=conn.skip_submitted,
            )
            conn.last_synced_at = _utc_now()
            conn.sync_status = "active"
            conn.last_error = None
            db.commit()
            synced += 1
        except HemisTokenExpiredError:
            conn.sync_status = "token_expired"
            conn.last_error = "HEMIS sessiyasi tugadi. Qayta ulaning."
            db.commit()
        except Exception as exc:
            logger.warning("Fonda HEMIS sinxronizatsiya xatosi: %s", type(exc).__name__)
            conn.last_error = f"Vaqtinchalik xato: {type(exc).__name__}"
            db.commit()

    return synced


async def upload_document_to_hemis(
    db: Session,
    user: User,
    assignment: Assignment,
    document_id: str | None = None,
    comment: str | None = None,
) -> HemisUploadResponse:
    if assignment.external_source != "hemis" or not assignment.external_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bu topshiriq HEMIS’dan yuklanmagan (tashqi ID yo‘q).",
        )

    conn = db.scalars(
        select(HemisConnection).where(HemisConnection.user_id == user.id)
    ).first()
    if conn is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Avval «HEMIS ulash» bo‘limida hisobingizni ulang.",
        )

    token = decrypt_hemis_token(conn.encrypted_token)
    if not token:
        conn.sync_status = "token_expired"
        conn.last_error = "HEMIS sessiyasi yaroqsiz. Qayta ulaning."
        db.commit()
        raise HemisTokenExpiredError()

    doc_stmt = (
        select(GeneratedDocument)
        .where(GeneratedDocument.assignment_id == assignment.id)
        .order_by(GeneratedDocument.created_at.desc())
    )
    if document_id:
        try:
            doc_uuid = UUID(document_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Hujjat ID formati noto‘g‘ri.",
            ) from exc
        doc_stmt = doc_stmt.where(GeneratedDocument.id == doc_uuid)

    doc = db.scalars(doc_stmt).first()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Avval tayyor DOCX hujjatni yarating.",
        )

    file_path = Path(doc.storage_path)
    if not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Yaratilgan DOCX fayl diskda topilmadi.",
        )

    file_bytes = file_path.read_bytes()
    client = HemisClient(conn.base_url)

    try:
        await client.upload_task_file(
            token=token,
            task_id=assignment.external_id,
            file_name=doc.file_name,
            file_bytes=file_bytes,
            mime_type=doc.mime_type,
            comment=comment,
        )
    except HemisTokenExpiredError:
        conn.sync_status = "token_expired"
        conn.last_error = "HEMIS sessiyasi tugadi. Qayta ulaning."
        db.commit()
        raise

    assignment.status = "submitted"
    sync_assignment_reminders(db, assignment)
    db.commit()

    return HemisUploadResponse(
        assignment_id=str(assignment.id),
        external_id=assignment.external_id,
        file_name=doc.file_name,
        status="submitted",
        detail=f"«{doc.file_name}» HEMIS’ga muvaffaqiyatli yuklandi.",
    )
