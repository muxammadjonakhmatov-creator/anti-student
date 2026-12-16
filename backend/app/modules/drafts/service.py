from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.modules.ai.provider import (
    AIProvider,
    AIProviderMaybeBilledError,
    AIProviderNonBillingError,
    DRAFT_SYSTEM_PROMPT,
    build_user_prompt,
    get_ai_provider,
)
from app.modules.ai.schemas import AIContext, ClarificationAnswerContext, DraftPayload
from app.modules.analysis.service import (
    compute_request_hash,
    estimate_reserved_cost_usd,
    reconcile_ai_usage_failure,
    reconcile_ai_usage_success,
    reserve_ai_usage,
    resolve_request_id,
)
from app.modules.assignments.models import Assignment
from app.modules.drafts.models import AssignmentDraft


def _render_markdown(payload: DraftPayload) -> str:
    parts = [f"# {payload.title}"]
    for sec in payload.sections:
        parts.append(f"## {sec.heading}\n\n{sec.content}")
    if payload.unverified_sources_note:
        parts.append(f"> Eslatma: {payload.unverified_sources_note}")
    return "\n\n".join(parts)


def list_assignment_drafts(db: Session, assignment_id: UUID) -> list[AssignmentDraft]:
    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Topshiriq topilmadi",
        )
    stmt = (
        select(AssignmentDraft)
        .where(AssignmentDraft.assignment_id == assignment_id)
        .order_by(AssignmentDraft.version.desc())
    )
    return list(db.scalars(stmt).all())


def _load_draft_context(
    db: Session,
    assignment_id: UUID,
) -> tuple[Assignment, AIContext]:
    stmt = (
        select(Assignment)
        .options(
            selectinload(Assignment.files),
            selectinload(Assignment.clarifications),
            selectinload(Assignment.analyses),
        )
        .where(Assignment.id == assignment_id)
    )
    assignment = db.scalars(stmt).first()
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Topshiriq topilmadi",
        )

    # Faqat ready_for_review (yoki qayta yaratishda draft_ready) holatida ruxsat etiladi
    if assignment.status not in ("ready_for_review", "draft_ready", "file_ready"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Qoralama yaratish bloklandi: topshiriq tahlili 'ready_for_review' "
                f"holatida bo‘lishi kerak (hozirgi holat: {assignment.status})."
            ),
        )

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


def generate_assignment_draft(
    db: Session,
    assignment_id: UUID,
    ai_consent_accepted: bool,
    provider: AIProvider | None = None,
    request_id: str | None = None,
) -> AssignmentDraft:
    if not ai_consent_accepted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Qoralama yaratish uchun foydalanuvchi roziligi talab qilinadi.",
        )

    resolved_request_id = resolve_request_id(request_id)
    req_hash = compute_request_hash(
        {
            "operation": "draft",
            "assignment_id": str(assignment_id),
            "ai_consent_accepted": True,
        }
    )

    try:
        active_provider = provider or get_ai_provider()
    except AIProviderNonBillingError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Qoralama yaratishda xatolik yuz berdi: {exc}",
        ) from exc

    assignment, ctx = _load_draft_context(db, assignment_id)
    latest_analysis_id = assignment.analyses[0].id if assignment.analyses else None
    db.rollback()
    prompt_tokens: int | None = None
    if active_provider.provider_name != "mock" and hasattr(active_provider, "count_input_tokens"):
        prompt_tokens = active_provider.count_input_tokens(
            DRAFT_SYSTEM_PROMPT,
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
        operation="draft",
        request_id=resolved_request_id,
        request_hash=req_hash,
        provider_name=active_provider.provider_name,
        model_name=active_provider.model_name,
        reserved_cost_usd=reserved_cost,
    )
    if outcome.is_replay:
        if outcome.existing_draft_id is not None:
            existing_draft = db.get(AssignmentDraft, outcome.existing_draft_id)
            if existing_draft is not None:
                return existing_draft
        drafts = list_assignment_drafts(db, assignment_id)
        if drafts:
            return drafts[0]
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Avvalgi qoralama topilmadi.",
        )
    assert outcome.usage_id is not None

    try:
        result = active_provider.generate_draft(ctx)
        # Qat'iy validatsiya
        validated_payload = DraftPayload.model_validate(result.payload.model_dump())
    except AIProviderNonBillingError as exc:
        reconcile_ai_usage_failure(db, outcome.usage_id, non_billing=True)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Qoralama yaratishda xatolik yuz berdi: {exc}",
        ) from exc
    except (AIProviderMaybeBilledError, Exception) as exc:
        reconcile_ai_usage_failure(db, outcome.usage_id, non_billing=False)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Qoralama yaratishda xatolik yuz berdi: {exc}",
        ) from exc

    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Topshiriq topilmadi",
        )

    max_ver = db.scalar(
        select(func.max(AssignmentDraft.version)).where(
            AssignmentDraft.assignment_id == assignment.id
        )
    )
    next_version = (max_ver or 0) + 1

    draft = AssignmentDraft(
        assignment_id=assignment.id,
        analysis_id=latest_analysis_id,
        version=next_version,
        provider=result.provider,
        model_name=result.model_name,
        title=validated_payload.title,
        sections_json=[s.model_dump() for s in validated_payload.sections],
        content_markdown=_render_markdown(validated_payload),
        unverified_sources_note=validated_payload.unverified_sources_note,
        status="draft_ready",
    )
    db.add(draft)
    db.flush()

    reconcile_ai_usage_success(
        db=db,
        usage_id=outcome.usage_id,
        provider_name=result.provider,
        model_name=result.model_name,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        actual_cost_usd=result.estimated_cost_usd,
        reserved_cost_usd=reserved_cost,
        result_draft_id=draft.id,
    )
    assignment.status = "draft_ready"
    db.commit()
    db.refresh(draft)
    return draft
