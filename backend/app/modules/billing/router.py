from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import get_current_user, verify_csrf_and_origin
from app.modules.auth.models import User
from app.modules.billing.dependencies import require_admin_user
from app.modules.billing.schemas import (
    AdminRejectRequest,
    BillingStatusOut,
    PaymentRequestCreate,
    PaymentRequestOut,
)
from app.modules.billing.service import (
    approve_payment_request,
    create_payment_request,
    get_billing_status,
    list_admin_payments,
    reject_payment_request,
)

router = APIRouter(prefix="/api/v1/billing", tags=["billing"])


@router.get("/status", response_model=BillingStatusOut)
def read_billing_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BillingStatusOut:
    return get_billing_status(db=db, user=current_user)


@router.post(
    "/payment-requests",
    response_model=PaymentRequestOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def submit_payment_request(
    payload: PaymentRequestCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaymentRequestOut:
    return create_payment_request(db=db, user=current_user, payload=payload)


@router.get("/admin/payments", response_model=list[PaymentRequestOut])
def read_admin_payments(
    status_filter: str | None = Query(default=None, alias="status"),
    _admin: User = Depends(require_admin_user),
    db: Session = Depends(get_db),
) -> list[PaymentRequestOut]:
    return list_admin_payments(db=db, status_filter=status_filter)


@router.post(
    "/admin/payments/{payment_id}/approve",
    response_model=PaymentRequestOut,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def approve_payment(
    payment_id: UUID,
    admin_user: User = Depends(require_admin_user),
    db: Session = Depends(get_db),
) -> PaymentRequestOut:
    return approve_payment_request(db=db, payment_id=payment_id, admin_user=admin_user)


@router.post(
    "/admin/payments/{payment_id}/reject",
    response_model=PaymentRequestOut,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def reject_payment(
    payment_id: UUID,
    payload: AdminRejectRequest | None = None,
    admin_user: User = Depends(require_admin_user),
    db: Session = Depends(get_db),
) -> PaymentRequestOut:
    note = payload.admin_note if payload is not None else None
    return reject_payment_request(
        db=db,
        payment_id=payment_id,
        admin_user=admin_user,
        admin_note=note,
    )
