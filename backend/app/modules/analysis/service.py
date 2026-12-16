from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.modules.ai.pricing import compute_worst_case_cost_usd, get_model_pricing
from app.modules.ai.provider import (
    AIProvider,
    AIProviderMaybeBilledError,
    AIProviderNonBillingError,
    SYSTEM_PROMPT,
    build_user_prompt,
    get_ai_provider,
)
from app.modules.ai.schemas import AIContext, ClarificationAnswerContext
from app.modules.analysis.models import AIUsage, AssignmentAnalysis, ClarificationItem
from app.modules.analysis.schemas import AnalysisOverviewOut, UsageSummaryOut
from app.modules.assignments.models import Assignment
from app.modules.auth.models import User

ACTIVE_AI_USAGE_STATUSES = ("reserved", "success", "failed")


def resolve_request_id(raw_request_id: str | None) -> str:
    if raw_request_id is None:
        return str(uuid4())
    cleaned = raw_request_id.strip()
    if not cleaned:
        return str(uuid4())
    if len(cleaned) > 64:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key uzunligi 64 belgidan oshmasligi kerak.",
        )
    return cleaned


def compute_request_hash(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _reservation_lease_seconds() -> int:
    return max(120, int(settings.ai_timeout_seconds * (settings.ai_max_retries + 2) + 60))


def estimate_reserved_cost_usd(
    provider_name: str,
    model_name: str,
    prompt_tokens: int | None = None,
) -> float:
    if provider_name == "mock":
        return 0.0
    if get_model_pricing(model_name) is not None:
        formula_cost = compute_worst_case_cost_usd(
            model_name=model_name,
            max_context_chars=settings.max_ai_context_chars,
            max_output_tokens=settings.ai_max_output_tokens,
            prompt_tokens=prompt_tokens,
        )
        if prompt_tokens is not None and prompt_tokens > 0:
            return formula_cost
        return max(formula_cost, settings.ai_fallback_cost_usd)
    return max(0.0, settings.ai_fallback_cost_usd)


def recover_stale_ai_reservations(
    db: Session,
    user_id: UUID | None = None,
    now: datetime | None = None,
) -> int:
    current_now = now or datetime.now(timezone.utc)
    stmt = (
        update(AIUsage)
        .where(
            AIUsage.status == "reserved",
            AIUsage.lease_expires_at.is_not(None),
            AIUsage.lease_expires_at <= current_now,
        )
        .values(status="failed", lease_expires_at=None)
    )
    if user_id is not None:
        stmt = stmt.where(AIUsage.user_id == user_id)
    res = db.execute(stmt)
    if user_id is None:
        db.commit()
    return int(res.rowcount or 0)


@dataclass(frozen=True)
class ReservationOutcome:
    usage_id: UUID | None
    is_replay: bool
    existing_draft_id: UUID | None = None


def reserve_ai_usage(
    db: Session,
    assignment_id: UUID,
    operation: str,
    request_id: str,
    request_hash: str,
    provider_name: str,
    model_name: str,
    reserved_cost_usd: float,
    before_commit: Callable[[], None] | None = None,
) -> ReservationOutcome:
    """
    Qisqa DB tranzaksiyasi: User qatorini FOR UPDATE bilan qulflab,
    idempotency, topshiriq va foydalanuvchi kunlik/oylik limitlarini tekshiradi,
    'reserved' yozuvini yaratadi va commit() qiladi.
    """
    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Topshiriq topilmadi",
        )

    user = db.scalars(
        select(User).where(User.id == assignment.user_id).with_for_update()
    ).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Foydalanuvchi topilmadi",
        )

    existing = db.scalars(
        select(AIUsage).where(
            AIUsage.user_id == user.id,
            AIUsage.operation == operation,
            AIUsage.request_id == request_id,
        )
    ).first()
    if existing is not None:
        if existing.request_hash != request_hash:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency-Key boshqa so‘rov ma’lumotlari bilan ishlatildi.",
            )
        if existing.status == "reserved":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Ushbu so‘rov hozir bajarilmoqda, biroz kuting.",
            )
        if existing.status == "success":
            existing_draft_id = existing.result_draft_id
            db.rollback()
            return ReservationOutcome(
                usage_id=None,
                is_replay=True,
                existing_draft_id=existing_draft_id,
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ushbu so‘rov avval xatolik bilan yakunlangan. Qayta urinish uchun yangi so‘rov yuboring.",
        )

    now_utc = datetime.now(timezone.utc)
    recover_stale_ai_reservations(db, user_id=user.id, now=now_utc)

    assignment_rows = list(
        db.scalars(
            select(AIUsage).where(
                AIUsage.assignment_id == assignment.id,
                AIUsage.status.in_(ACTIVE_AI_USAGE_STATUSES),
            )
        ).all()
    )
    if len(assignment_rows) >= settings.ai_max_runs_per_assignment:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Ushbu topshiriq uchun AI so‘rovlar limiti ({settings.ai_max_runs_per_assignment}) tugadi.",
        )

    assignment_cost = sum(float(u.estimated_cost_usd) for u in assignment_rows)
    if assignment_cost >= settings.ai_max_cost_per_assignment_usd or (
        reserved_cost_usd > 0
        and assignment_cost + reserved_cost_usd > settings.ai_max_cost_per_assignment_usd
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Ushbu topshiriq uchun AI xarajat limiti tugadi.",
        )

    day_start_utc = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start_utc = now_utc.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    daily_cost = float(
        db.scalar(
            select(func.coalesce(func.sum(AIUsage.estimated_cost_usd), 0.0)).where(
                AIUsage.user_id == user.id,
                AIUsage.status.in_(ACTIVE_AI_USAGE_STATUSES),
                AIUsage.created_at >= day_start_utc,
            )
        )
        or 0.0
    )
    if settings.ai_daily_cost_limit_usd > 0 and (
        daily_cost >= settings.ai_daily_cost_limit_usd
        or (
            reserved_cost_usd > 0
            and daily_cost + reserved_cost_usd > settings.ai_daily_cost_limit_usd
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Kunlik AI xarajat limiti tugadi.",
        )

    monthly_cost = float(
        db.scalar(
            select(func.coalesce(func.sum(AIUsage.estimated_cost_usd), 0.0)).where(
                AIUsage.user_id == user.id,
                AIUsage.status.in_(ACTIVE_AI_USAGE_STATUSES),
                AIUsage.created_at >= month_start_utc,
            )
        )
        or 0.0
    )
    if settings.ai_monthly_cost_limit_usd > 0 and (
        monthly_cost >= settings.ai_monthly_cost_limit_usd
        or (
            reserved_cost_usd > 0
            and monthly_cost + reserved_cost_usd > settings.ai_monthly_cost_limit_usd
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Oylik AI xarajat limiti tugadi.",
        )

    if before_commit is not None:
        before_commit()

    usage_id = uuid4()
    usage = AIUsage(
        id=usage_id,
        user_id=user.id,
        assignment_id=assignment.id,
        request_id=request_id,
        request_hash=request_hash,
        provider=provider_name,
        model_name=model_name,
        operation=operation,
        input_tokens=0,
        output_tokens=0,
        estimated_cost_usd=reserved_cost_usd,
        status="reserved",
        lease_expires_at=now_utc + timedelta(seconds=_reservation_lease_seconds()),
    )
    db.add(usage)
    db.commit()
    return ReservationOutcome(usage_id=usage_id, is_replay=False)


def reconcile_ai_usage_success(
    db: Session,
    usage_id: UUID,
    provider_name: str,
    model_name: str,
    input_tokens: int,
    output_tokens: int,
    actual_cost_usd: float,
    reserved_cost_usd: float,
    result_analysis_id: UUID | None = None,
    result_draft_id: UUID | None = None,
) -> bool:
    if provider_name == "mock":
        final_cost = 0.0
    elif actual_cost_usd > 0:
        final_cost = actual_cost_usd
    else:
        final_cost = reserved_cost_usd

    res = db.execute(
        update(AIUsage)
        .where(AIUsage.id == usage_id, AIUsage.status == "reserved")
        .values(
            provider=provider_name,
            model_name=model_name,
            input_tokens=max(0, int(input_tokens)),
            output_tokens=max(0, int(output_tokens)),
            estimated_cost_usd=final_cost,
            status="success",
            result_analysis_id=result_analysis_id,
            result_draft_id=result_draft_id,
            lease_expires_at=None,
        )
    )
    return (res.rowcount or 0) == 1


def reconcile_ai_usage_failure(
    db: Session,
    usage_id: UUID,
    non_billing: bool,
) -> bool:
    if non_billing:
        values = {
            "status": "released",
            "input_tokens": 0,
            "output_tokens": 0,
            "estimated_cost_usd": 0.0,
            "lease_expires_at": None,
        }
    else:
        values = {
            "status": "failed",
            "lease_expires_at": None,
        }
    res = db.execute(
        update(AIUsage)
        .where(AIUsage.id == usage_id, AIUsage.status == "reserved")
        .values(**values)
    )
    db.commit()
    return (res.rowcount or 0) == 1


def build_usage_summary(db: Session, assignment_id: UUID) -> UsageSummaryOut:
    rows = list(
        db.scalars(
            select(AIUsage).where(
                AIUsage.assignment_id == assignment_id,
                AIUsage.status.in_(ACTIVE_AI_USAGE_STATUSES),
            )
        ).all()
    )
    return UsageSummaryOut(
        total_runs=len(rows),
        total_input_tokens=sum(r.input_tokens for r in rows),
        total_output_tokens=sum(r.output_tokens for r in rows),
        total_estimated_cost_usd=round(sum(float(r.estimated_cost_usd) for r in rows), 6),
    )


def get_analysis_overview(db: Session, assignment_id: UUID) -> AnalysisOverviewOut:
    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Topshiriq topilmadi",
        )

    latest = db.scalars(
        select(AssignmentAnalysis)
        .where(AssignmentAnalysis.assignment_id == assignment_id)
        .order_by(AssignmentAnalysis.created_at.desc())
    ).first()

    clarifications = list(
        db.scalars(
            select(ClarificationItem)
            .where(ClarificationItem.assignment_id == assignment_id)
            .order_by(ClarificationItem.asked_at.asc())
        ).all()
    )

    return AnalysisOverviewOut(
        assignment_id=assignment.id,
        assignment_status=assignment.status,
        latest_analysis=latest,
        clarifications=clarifications,
        usage_summary=build_usage_summary(db, assignment.id),
    )


def _load_assignment_context(db: Session, assignment_id: UUID) -> tuple[Assignment, AIContext]:
    stmt = (
        select(Assignment)
        .options(selectinload(Assignment.files), selectinload(Assignment.clarifications))
        .where(Assignment.id == assignment_id)
    )
    assignment = db.scalars(stmt).first()
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Topshiriq topilmadi",
        )

    # Faqat izoh, tayyor fayl matnlari va berilgan javoblar yuboriladi (HEMIS/shaxsiy ma'lumot yo'q)
    doc_texts = [
        f.extracted_text
        for f in assignment.files
        if f.extract_status == "ready" and f.extracted_text
    ]
    answered = [
        ClarificationAnswerContext(
            field_key=c.field_key,
            question_text=c.question_text,
            answer_text=c.answer_text,
        )
        for c in assignment.clarifications
        if c.status == "answered" and c.answer_text
    ]

    ctx = AIContext(
        course_name=assignment.course_name,
        title=assignment.title,
        instructions=assignment.instructions,
        document_texts=doc_texts,
        clarification_answers=answered,
    )
    return assignment, ctx


def run_assignment_analysis(
    db: Session,
    assignment_id: UUID,
    ai_consent_accepted: bool,
    operation: str = "analyze",
    provider: AIProvider | None = None,
    request_id: str | None = None,
    request_hash: str | None = None,
    before_commit: Callable[[], None] | None = None,
) -> AnalysisOverviewOut:
    if not ai_consent_accepted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="AI tahlili uchun foydalanuvchi roziligi talab qilinadi.",
        )

    resolved_request_id = resolve_request_id(request_id)
    resolved_request_hash = request_hash or compute_request_hash(
        {
            "operation": operation,
            "assignment_id": str(assignment_id),
            "ai_consent_accepted": True,
        }
    )

    try:
        active_provider = provider or get_ai_provider()
    except AIProviderNonBillingError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI tahlilida xatolik yuz berdi: {exc}",
        ) from exc

    _, ctx = _load_assignment_context(db, assignment_id)
    db.rollback()
    prompt_tokens: int | None = None
    if active_provider.provider_name != "mock" and hasattr(active_provider, "count_input_tokens"):
        prompt_tokens = active_provider.count_input_tokens(
            SYSTEM_PROMPT,
            build_user_prompt(ctx),
        )

    reserved_cost = estimate_reserved_cost_usd(
        provider_name=active_provider.provider_name,
        model_name=active_provider.model_name,
        prompt_tokens=prompt_tokens,
    )

    outcome = reserve_ai_usage(
        db=db,
        assignment_id=assignment_id,
        operation=operation,
        request_id=resolved_request_id,
        request_hash=resolved_request_hash,
        provider_name=active_provider.provider_name,
        model_name=active_provider.model_name,
        reserved_cost_usd=reserved_cost,
        before_commit=before_commit,
    )
    if outcome.is_replay:
        return get_analysis_overview(db, assignment_id)
    assert outcome.usage_id is not None

    # Reanalyze holatida commit qilingan yangi javobni o'qib, o'qish tranzaksiyasini yopamiz
    if before_commit is not None:
        _, ctx = _load_assignment_context(db, assignment_id)
        db.rollback()

    try:
        result = active_provider.analyze(ctx)
    except AIProviderNonBillingError as exc:
        reconcile_ai_usage_failure(db, outcome.usage_id, non_billing=True)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI tahlilida xatolik yuz berdi: {exc}",
        ) from exc
    except (AIProviderMaybeBilledError, Exception) as exc:
        reconcile_ai_usage_failure(db, outcome.usage_id, non_billing=False)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI tahlilida xatolik yuz berdi: {exc}",
        ) from exc

    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Topshiriq topilmadi",
        )

    payload = result.payload
    needs_clarification = bool(payload.missing_fields or payload.clarification_questions)
    next_status = "needs_info" if needs_clarification else "ready_for_review"

    analysis = AssignmentAnalysis(
        assignment_id=assignment.id,
        provider=result.provider,
        model_name=result.model_name,
        task_type=payload.task_type,
        topic=payload.topic,
        requirements_json=payload.requirements,
        missing_fields_json=payload.missing_fields,
        confidence=payload.confidence,
        evidence_json=payload.evidence,
        result_status=next_status,
    )
    db.add(analysis)
    db.flush()

    for q in payload.clarification_questions:
        db.add(
            ClarificationItem(
                assignment_id=assignment.id,
                analysis_id=analysis.id,
                field_key=q.field_key,
                question_text=q.question_text,
                status="open",
            )
        )

    reconcile_ai_usage_success(
        db=db,
        usage_id=outcome.usage_id,
        provider_name=result.provider,
        model_name=result.model_name,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        actual_cost_usd=result.estimated_cost_usd,
        reserved_cost_usd=reserved_cost,
        result_analysis_id=analysis.id,
    )
    assignment.status = next_status
    db.commit()
    return get_analysis_overview(db, assignment.id)


def answer_clarification_and_reanalyze(
    db: Session,
    assignment_id: UUID,
    question_id: UUID,
    answer_text: str,
    provider: AIProvider | None = None,
    request_id: str | None = None,
) -> AnalysisOverviewOut:
    item = db.get(ClarificationItem, question_id)
    if item is None or item.assignment_id != assignment_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Savol topilmadi",
        )

    cleaned_answer = answer_text.strip()
    req_hash = compute_request_hash(
        {
            "operation": "reanalyze",
            "assignment_id": str(assignment_id),
            "question_id": str(question_id),
            "answer_text": cleaned_answer,
        }
    )

    def _mark_answered() -> None:
        target = db.get(ClarificationItem, question_id)
        if target is None or target.assignment_id != assignment_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Savol topilmadi",
            )
        target.answer_text = cleaned_answer
        target.status = "answered"
        target.answered_at = datetime.now(timezone.utc)

    return run_assignment_analysis(
        db=db,
        assignment_id=assignment_id,
        ai_consent_accepted=True,
        operation="reanalyze",
        provider=provider,
        request_id=request_id,
        request_hash=req_hash,
        before_commit=_mark_answered,
    )
