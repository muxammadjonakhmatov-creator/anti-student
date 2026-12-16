from fastapi import APIRouter, Depends, Header, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.assignments.models import Assignment
from app.modules.auth.dependencies import get_owned_assignment, verify_csrf_and_origin
from app.modules.billing.dependencies import require_active_subscription
from app.modules.drafts.schemas import AssignmentDraftOut, DraftGenerateRequest
from app.modules.drafts.service import (
    generate_assignment_draft,
    list_assignment_drafts,
)

router = APIRouter(prefix="/api/v1/assignments", tags=["assignment-drafts"])


@router.get("/{assignment_id}/drafts", response_model=list[AssignmentDraftOut])
def get_drafts(
    assignment: Assignment = Depends(get_owned_assignment),
    db: Session = Depends(get_db),
) -> list:
    return list_assignment_drafts(db, assignment.id)


@router.post(
    "/{assignment_id}/drafts",
    response_model=AssignmentDraftOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_and_origin), Depends(require_active_subscription)],
)
def create_draft(
    payload: DraftGenerateRequest,
    assignment: Assignment = Depends(get_owned_assignment),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> object:
    return generate_assignment_draft(
        db=db,
        assignment_id=assignment.id,
        ai_consent_accepted=payload.ai_consent_accepted,
        request_id=idempotency_key or payload.request_id,
    )
