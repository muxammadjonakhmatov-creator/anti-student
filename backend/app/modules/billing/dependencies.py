from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.billing.models import Subscription
from app.modules.billing.service import get_active_subscription, is_admin_email


def require_admin_user(
    current_user: User = Depends(get_current_user),
) -> User:
    if not is_admin_email(current_user.email):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu bo‘lim faqat administratorlar uchun",
        )
    return current_user


def require_active_subscription(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Subscription:
    sub = get_active_subscription(db, current_user.id)
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Bu funksiyadan foydalanish uchun faol obuna talab qilinadi. «Tariflar» bo‘limidan obunani faollashtiring.",
        )
    return sub
