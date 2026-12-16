from datetime import datetime
from uuid import UUID
import re

from pydantic import BaseModel, field_validator


class PlanOut(BaseModel):
    code: str
    name: str
    amount_uzs: int
    duration_days: int
    description: str


class SubscriptionOut(BaseModel):
    plan_code: str
    plan_name: str
    status: str
    starts_at: datetime
    expires_at: datetime


class PaymentRequestOut(BaseModel):
    id: UUID
    user_id: UUID
    user_email: str | None = None
    user_full_name: str | None = None
    plan_code: str
    plan_name: str
    amount_uzs: int
    duration_days: int
    reference_code: str
    card_last4: str | None = None
    status: str
    admin_note: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime


class PaymentRequestCreate(BaseModel):
    plan_code: str
    card_last4: str

    @field_validator("card_last4")
    @classmethod
    def validate_last4(cls, v: str) -> str:
        digits = re.sub(r"\D", "", v.strip())
        if len(digits) != 4:
            raise ValueError("To‘lov qilingan kartaning oxirgi 4 ta raqamini kiriting")
        return digits


class BillingStatusOut(BaseModel):
    is_admin: bool
    has_active_subscription: bool
    subscription: SubscriptionOut | None = None
    pending_payment: PaymentRequestOut | None = None
    plans: list[PlanOut]
    payment_card_number: str
    payment_card_holder: str
    payment_note: str


class AdminRejectRequest(BaseModel):
    admin_note: str | None = None
