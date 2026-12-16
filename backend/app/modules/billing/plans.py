from dataclasses import dataclass


@dataclass(frozen=True)
class PaidPlan:
    code: str
    name: str
    amount_uzs: int
    duration_days: int
    description: str


PAID_PLANS: tuple[PaidPlan, ...] = (
    PaidPlan(
        code="monthly_pro",
        name="Talaba Pro (1 oy)",
        amount_uzs=19000,
        duration_days=30,
        description="AI tahlil, qoralama, DOCX eksporti va HEMIS avtomatik sinxronizatsiyasi",
    ),
    PaidPlan(
        code="semester_pro",
        name="Semestr Pro (4 oy)",
        amount_uzs=65000,
        duration_days=120,
        description="Butun semestr uchun chegirmali paket (oyiga 16 250 so‘m)",
    ),
)

PLANS_BY_CODE: dict[str, PaidPlan] = {plan.code: plan for plan in PAID_PLANS}
