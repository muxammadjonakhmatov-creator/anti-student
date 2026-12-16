from datetime import datetime, timedelta, timezone
import logging
import secrets
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.modules.auth.models import User
from app.modules.auth.security import ensure_utc
from app.modules.billing.models import PaymentRequest, Subscription
from app.modules.billing.plans import PAID_PLANS, PLANS_BY_CODE
from app.modules.billing.schemas import (
    BillingStatusOut,
    PaymentRequestCreate,
    PaymentRequestOut,
    PlanOut,
    SubscriptionOut,
)
from app.modules.email.provider import EmailPayload, get_email_provider

logger = logging.getLogger("hemis.billing")

_REF_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def is_admin_email(email: str) -> bool:
    return email.strip().lower() in settings.admin_emails


def _generate_reference_code(db: Session) -> str:
    for _ in range(10):
        suffix = "".join(secrets.choice(_REF_ALPHABET) for _ in range(4))
        code = f"HY-{suffix}"
        exists = db.scalar(
            select(PaymentRequest.id).where(PaymentRequest.reference_code == code)
        )
        if exists is None:
            return code
    return f"HY-{secrets.token_hex(3).upper()}"


def _to_payment_out(record: PaymentRequest, user: User | None = None) -> PaymentRequestOut:
    u = user or record.user
    return PaymentRequestOut(
        id=record.id,
        user_id=record.user_id,
        user_email=u.email if u is not None else None,
        user_full_name=u.full_name if u is not None else None,
        plan_code=record.plan_code,
        plan_name=record.plan_name,
        amount_uzs=record.amount_uzs,
        duration_days=record.duration_days,
        reference_code=record.reference_code,
        card_last4=record.card_last4,
        status=record.status,
        admin_note=record.admin_note,
        reviewed_at=record.reviewed_at,
        created_at=record.created_at,
    )


def _to_subscription_out(sub: Subscription) -> SubscriptionOut:
    return SubscriptionOut(
        plan_code=sub.plan_code,
        plan_name=sub.plan_name,
        status=sub.status,
        starts_at=ensure_utc(sub.starts_at),
        expires_at=ensure_utc(sub.expires_at),
    )


def get_active_subscription(db: Session, user_id: UUID) -> Subscription | None:
    sub = db.scalar(select(Subscription).where(Subscription.user_id == user_id))
    if sub is None:
        return None
    if sub.status != "active":
        return None
    if ensure_utc(sub.expires_at) <= utc_now():
        return None
    return sub


def get_billing_status(db: Session, user: User) -> BillingStatusOut:
    sub = get_active_subscription(db, user.id)
    pending = db.scalar(
        select(PaymentRequest)
        .where(
            PaymentRequest.user_id == user.id,
            PaymentRequest.status == "pending",
        )
        .order_by(PaymentRequest.created_at.desc())
    )
    return BillingStatusOut(
        is_admin=is_admin_email(user.email),
        has_active_subscription=sub is not None,
        subscription=_to_subscription_out(sub) if sub is not None else None,
        pending_payment=_to_payment_out(pending, user) if pending is not None else None,
        plans=[
            PlanOut(
                code=p.code,
                name=p.name,
                amount_uzs=p.amount_uzs,
                duration_days=p.duration_days,
                description=p.description,
            )
            for p in PAID_PLANS
        ],
        payment_card_number=settings.payment_card_number,
        payment_card_holder=settings.payment_card_holder,
        payment_note=settings.payment_note,
    )


def create_payment_request(
    db: Session,
    user: User,
    payload: PaymentRequestCreate,
) -> PaymentRequestOut:
    plan = PLANS_BY_CODE.get(payload.plan_code)
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tanlangan tarif topilmadi",
        )

    existing_pending = db.scalar(
        select(PaymentRequest).where(
            PaymentRequest.user_id == user.id,
            PaymentRequest.status == "pending",
        )
    )
    if existing_pending is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Sizda allaqachon tasdiqlanishini kutayotgan to‘lov so‘rovi mavjud",
        )

    record = PaymentRequest(
        user_id=user.id,
        plan_code=plan.code,
        plan_name=plan.name,
        amount_uzs=plan.amount_uzs,
        duration_days=plan.duration_days,
        reference_code=_generate_reference_code(db),
        card_last4=payload.card_last4,
        status="pending",
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return _to_payment_out(record, user)


def list_admin_payments(
    db: Session,
    status_filter: str | None = None,
) -> list[PaymentRequestOut]:
    stmt = (
        select(PaymentRequest)
        .options(joinedload(PaymentRequest.user))
        .order_by(PaymentRequest.created_at.desc())
    )
    if status_filter in {"pending", "approved", "rejected"}:
        stmt = stmt.where(PaymentRequest.status == status_filter)
    rows = list(db.scalars(stmt).all())
    return [_to_payment_out(row) for row in rows]


def _send_activation_email(user: User, sub: Subscription) -> None:
    expires_str = ensure_utc(sub.expires_at).strftime("%Y-%m-%d %H:%M UTC")
    body = (
        f"Assalomu alaykum, {user.full_name}!\n\n"
        f"Sizning to‘lovingiz tasdiqlandi va «{sub.plan_name}» tarifiga muvaffaqiyatli ulandingiz.\n"
        f"Obuna amal qilish muddati: {expires_str} gacha.\n\n"
        f"Ilovaga qaytish: {settings.public_app_url}\n\n"
        "Hurmat bilan,\n"
        "HEMIS Yordamchi jamoasi"
    )
    try:
        get_email_provider().send_email(
            EmailPayload(
                to_email=user.email,
                subject="Siz tarifga ulandingiz — HEMIS Yordamchi",
                text_body=body,
            )
        )
    except Exception as exc:
        logger.warning("Tarif faollashtirish xatini yuborishda xato: %s", type(exc).__name__)


def approve_payment_request(
    db: Session,
    payment_id: UUID,
    admin_user: User,
) -> PaymentRequestOut:
    record = db.scalar(
        select(PaymentRequest)
        .options(joinedload(PaymentRequest.user))
        .where(PaymentRequest.id == payment_id)
    )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="To‘lov so‘rovi topilmadi",
        )
    if record.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bu to‘lov so‘rovi allaqachon ko‘rib chiqilgan",
        )

    now = utc_now()
    record.status = "approved"
    record.reviewed_by_user_id = admin_user.id
    record.reviewed_at = now

    sub = db.scalar(select(Subscription).where(Subscription.user_id == record.user_id))
    delta = timedelta(days=record.duration_days)
    if sub is None:
        sub = Subscription(
            user_id=record.user_id,
            plan_code=record.plan_code,
            plan_name=record.plan_name,
            status="active",
            starts_at=now,
            expires_at=now + delta,
        )
        db.add(sub)
    else:
        current_exp = ensure_utc(sub.expires_at)
        base_time = current_exp if (sub.status == "active" and current_exp > now) else now
        if sub.status != "active" or current_exp <= now:
            sub.starts_at = now
        sub.plan_code = record.plan_code
        sub.plan_name = record.plan_name
        sub.status = "active"
        sub.expires_at = base_time + delta

    db.commit()
    db.refresh(record)
    db.refresh(sub)

    target_user = record.user or db.get(User, record.user_id)
    if target_user is not None:
        _send_activation_email(target_user, sub)

    return _to_payment_out(record, target_user)


def reject_payment_request(
    db: Session,
    payment_id: UUID,
    admin_user: User,
    admin_note: str | None = None,
) -> PaymentRequestOut:
    record = db.scalar(
        select(PaymentRequest)
        .options(joinedload(PaymentRequest.user))
        .where(PaymentRequest.id == payment_id)
    )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="To‘lov so‘rovi topilmadi",
        )
    if record.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bu to‘lov so‘rovi allaqachon ko‘rib chiqilgan",
        )

    record.status = "rejected"
    record.admin_note = admin_note.strip() if admin_note else None
    record.reviewed_by_user_id = admin_user.id
    record.reviewed_at = utc_now()

    db.commit()
    db.refresh(record)
    return _to_payment_out(record)
