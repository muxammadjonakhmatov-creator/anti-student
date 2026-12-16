from datetime import datetime, timezone
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.analysis.models import ClarificationItem
from app.modules.analysis.service import run_assignment_analysis
from app.modules.assignments.models import Assignment
from app.modules.auth.models import User
from app.modules.auth.security import ensure_utc
from app.modules.billing.models import Subscription
from app.modules.documents.service import export_draft_to_docx
from app.modules.drafts.service import generate_assignment_draft
from app.modules.email.provider import EmailPayload, get_email_provider
from app.modules.hemis.models import HemisConnection
from app.modules.hemis.service import upload_document_to_hemis

logger = logging.getLogger("hemis.auto_queue")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _send_ready_email(user: User, assignment: Assignment, auto_uploaded: bool) -> None:
    status_line = (
        "Tayyorlangan Word (.docx) fayli HEMIS portaliga avtomatik yuklandi."
        if auto_uploaded
        else "Tayyorlangan Word (.docx) fayli ilovada tasdiqlashingizni kutmoqda."
    )
    body = (
        f"Assalomu alaykum, {user.full_name or 'Talaba'}!\n\n"
        f"«{assignment.course_name} — {assignment.title}» topshirig‘i tayyor bo‘ldi.\n"
        f"{status_line}\n\n"
        f"Ilovani ochish: {settings.public_app_url}\n\n"
        "Hurmat bilan,\n"
        "HEMIS Student"
    )
    try:
        get_email_provider().send_email(
            EmailPayload(
                to_email=user.email,
                subject="Topshiriq tayyor — HEMIS Student",
                text_body=body,
            )
        )
    except Exception as exc:
        logger.warning("Topshiriq tayyor xatini yuborishda xato: %s", type(exc).__name__)



def _has_sufficient_clarity(db: Session, assignment: Assignment) -> bool:
    has_answered = any(c.status == "answered" and c.answer_text for c in assignment.clarifications)
    if has_answered:
        return True
    has_file_text = any(
        f.extract_status == "ready" and f.extracted_text and len(f.extracted_text.strip()) >= 30
        for f in assignment.files
    )
    if has_file_text:
        return True
    raw_inst = (assignment.instructions or "").strip()
    # Metadata-only qisqa izohlar (masalan faqat "Turi: ..." bo'lsa) yetarli emas
    clean_lines = [
        line.strip()
        for line in raw_inst.splitlines()
        if line.strip() and not line.strip().startswith(("Turi:", "Mashg‘ulot:", "Maksimal ball:", "O‘qituvchi:"))
    ]
    meaningful_text = " ".join(clean_lines).strip()
    return len(meaningful_text) >= 25


def _pause_for_clarification(db: Session, user: User, assignment: Assignment) -> None:
    existing_open = db.scalar(
        select(ClarificationItem).where(
            ClarificationItem.assignment_id == assignment.id,
            ClarificationItem.status == "open",
        )
    )
    if existing_open is None:
        analysis_id = assignment.analyses[0].id if assignment.analyses else None
        if analysis_id is not None:
            db.add(
                ClarificationItem(
                    assignment_id=assignment.id,
                    analysis_id=analysis_id,
                    field_key="teacher_requirements",
                    question_text=(
                        f"«{assignment.course_name} — {assignment.title}» topshirig‘iga berilgan izoh tushunarsiz yoki yetarli emas. "
                        "Sifatli va talab darajasida bajarishim uchun o‘qituvchi aynan nima talab qilganini batafsilroq yozib bera olasizmi?"
                    ),
                    status="open",
                )
            )
    assignment.status = "needs_info"
    assignment.prep_progress = 15
    assignment.prep_stage = "Talabadan izoh kutilmoqda..."
    db.commit()


async def prepare_single_assignment(
    db: Session,
    user: User,
    assignment: Assignment,
    conn: HemisConnection | None = None,
) -> bool:
    now = _utc_now()
    if ensure_utc(assignment.deadline_at) <= now:
        return False

    try:
        assignment.status = "preparing"
        assignment.prep_progress = 20
        assignment.prep_stage = "Topshiriq mazmuni tahlil qilinmoqda..."
        assignment.prep_error = None
        db.commit()

        overview = run_assignment_analysis(
            db=db,
            assignment_id=assignment.id,
            ai_consent_accepted=True,
            operation="analyze",
        )
        db.refresh(assignment)
        if not _has_sufficient_clarity(db, assignment) or overview.assignment_status == "needs_info":
            _pause_for_clarification(db, user, assignment)
            return False

        assignment.prep_progress = 55
        assignment.prep_stage = "Sifatli qoralama tayyorlanmoqda..."
        db.commit()

        draft = generate_assignment_draft(
            db=db,
            assignment_id=assignment.id,
            ai_consent_accepted=True,
        )

        assignment.prep_progress = 85
        assignment.prep_stage = "Word (.docx) hujjati yaratilmoqda..."
        db.commit()

        doc = export_draft_to_docx(
            db=db,
            assignment_id=assignment.id,
            draft_id=draft.id,
        )

        assignment.prep_progress = 100
        assignment.prep_stage = "Tayyor"
        assignment.status = "file_ready"
        db.commit()

        auto_uploaded = False
        if (
            conn is not None
            and conn.auto_upload_enabled
            and assignment.external_source == "hemis"
            and ensure_utc(assignment.deadline_at) > _utc_now()
        ):
            try:
                await upload_document_to_hemis(
                    db=db,
                    user=user,
                    assignment=assignment,
                    document_id=doc.id,
                )
                auto_uploaded = True
            except Exception as upload_exc:
                logger.warning("Avto-yuklashda xato: %s", type(upload_exc).__name__)
                assignment.prep_error = "Avtomatik yuklashda xato — qo‘lda yuklab ko‘ring"
                db.commit()

        _send_ready_email(user, assignment, auto_uploaded)
        return True
    except Exception as exc:
        logger.warning("Avto-tayyorlashda xato: %s", type(exc).__name__)
        assignment.prep_error = str(exc)[:300]
        assignment.prep_stage = "Tayyorlashda xatolik"
        if assignment.status == "preparing":
            assignment.status = "ready_for_review"
        db.commit()
        return False


async def process_auto_preparation_queue(db: Session) -> int:
    now = _utc_now()
    active_subs = list(
        db.scalars(
            select(Subscription).where(Subscription.status == "active")
        ).all()
    )
    processed = 0
    for sub in active_subs:
        if ensure_utc(sub.expires_at) <= now:
            continue
        user = db.get(User, sub.user_id)
        if user is None or not user.is_active:
            continue

        conn = db.scalar(
            select(HemisConnection).where(HemisConnection.user_id == user.id)
        )
        allowed_statuses = ["preparing"]
        if conn is None or conn.auto_prepare_enabled:
            allowed_statuses.append("new")

        # Prioritet: eng yaqin muddatli (deadline_at ASC), muddati o'tmagan topshiriq
        next_assignment = db.scalar(
            select(Assignment)
            .where(
                Assignment.user_id == user.id,
                Assignment.status.in_(allowed_statuses),
                Assignment.deadline_at > now,
            )
            .order_by(Assignment.deadline_at.asc())
        )
        if next_assignment is None:
            continue

        ok = await prepare_single_assignment(db=db, user=user, assignment=next_assignment, conn=conn)
        if ok:
            processed += 1

    return processed
