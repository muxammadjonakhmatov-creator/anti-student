import secrets
from urllib.parse import urlparse
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.database import get_db
from app.modules.assignments.models import Assignment
from app.modules.auth.models import User, UserSession
from app.modules.auth.security import ensure_utc, hash_session_token, utc_now

MUTATING_METHODS = {"POST", "PATCH", "PUT", "DELETE"}


def _extract_origin(value: str) -> str | None:
    try:
        parsed = urlparse(value)
    except Exception:
        return None
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}".lower()
    return None


def verify_csrf_and_origin(request: Request) -> None:
    if request.method.upper() not in MUTATING_METHODS:
        return

    allowed_origins = {o.rstrip("/").lower() for o in settings.cors_origins}
    host = request.headers.get("host")
    if host:
        allowed_origins.add(f"{request.url.scheme}://{host}".lower())

    origin_header = request.headers.get("origin")
    referer_header = request.headers.get("referer")
    source_origin = None
    if origin_header:
        source_origin = _extract_origin(origin_header)
    elif referer_header:
        source_origin = _extract_origin(referer_header)

    if source_origin is not None and source_origin not in allowed_origins:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="So‘rov manbasi ruxsat etilmagan",
        )

    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    header_token = request.headers.get("X-CSRF-Token")
    if (
        not cookie_token
        or not header_token
        or not secrets.compare_digest(cookie_token, header_token)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF tekshiruvi muvaffaqiyatsiz",
        )


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tizimga kirish talab qilinadi",
        )

    token_hash = hash_session_token(raw_token)
    stmt = (
        select(UserSession)
        .options(joinedload(UserSession.user))
        .where(UserSession.token_hash == token_hash)
    )
    session = db.scalars(stmt).first()
    now = utc_now()

    if (
        session is None
        or session.revoked_at is not None
        or ensure_utc(session.expires_at) <= now
        or session.user is None
        or not session.user.is_active
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessiya yaroqsiz yoki muddati tugagan",
        )

    return session.user


def get_owned_assignment(
    assignment_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Assignment:
    stmt = select(Assignment).where(
        Assignment.id == assignment_id,
        Assignment.user_id == current_user.id,
    )
    assignment = db.scalars(stmt).first()
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Topshiriq topilmadi",
        )
    return assignment
