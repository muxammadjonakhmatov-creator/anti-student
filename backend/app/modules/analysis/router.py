from uuid import UUID

from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.analysis.schemas import (
    AnalysisOverviewOut,
    AnalyzeRequest,
    ClarificationAnswerRequest,
)
from app.modules.analysis.service import (
    answer_clarification_and_reanalyze,
    get_analysis_overview,
    run_assignment_analysis,
)
from app.modules.assignments.models import Assignment
from app.modules.auth.dependencies import get_owned_assignment, verify_csrf_and_origin
from app.modules.billing.dependencies import require_active_subscription

router = APIRouter(prefix="/api/v1/assignments", tags=["assignment-analysis"])


@router.get("/{assignment_id}/analysis", response_model=AnalysisOverviewOut)
def read_assignment_analysis(
    assignment: Assignment = Depends(get_owned_assignment),
    db: Session = Depends(get_db),
) -> AnalysisOverviewOut:
    return get_analysis_overview(db, assignment.id)


@router.post(
    "/{assignment_id}/analyze",
    response_model=AnalysisOverviewOut,
    dependencies=[Depends(verify_csrf_and_origin), Depends(require_active_subscription)],
)
def analyze_assignment(
    payload: AnalyzeRequest,
    assignment: Assignment = Depends(get_owned_assignment),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> AnalysisOverviewOut:
    return run_assignment_analysis(
        db=db,
        assignment_id=assignment.id,
        ai_consent_accepted=payload.ai_consent_accepted,
        operation="analyze",
        request_id=idempotency_key or payload.request_id,
    )


@router.post(
    "/{assignment_id}/clarifications/{question_id}/answer",
    response_model=AnalysisOverviewOut,
    dependencies=[Depends(verify_csrf_and_origin), Depends(require_active_subscription)],
)
def answer_clarification(
    question_id: UUID,
    payload: ClarificationAnswerRequest,
    assignment: Assignment = Depends(get_owned_assignment),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> AnalysisOverviewOut:
    return answer_clarification_and_reanalyze(
        db=db,
        assignment_id=assignment.id,
        question_id=question_id,
        answer_text=payload.answer_text,
        request_id=idempotency_key or payload.request_id,
    )
