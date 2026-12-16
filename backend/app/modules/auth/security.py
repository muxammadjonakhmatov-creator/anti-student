import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.auth.models import AuthRateLimit

try:
    from pwdlib import PasswordHash
    from pwdlib.hashers.argon2 import Argon2Hasher

    _password_hasher = PasswordHash((Argon2Hasher(),))
except ImportError:  # pragma: no cover
    _password_hasher = None

_DUMMY_HASH: str | None = None


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _get_hasher():
    if _password_hasher is None:
        raise RuntimeError(
            "Parol hash’lash kutubxonasi (pwdlib[argon2]) o‘rnatilmagan"
        )
    return _password_hasher


def hash_password(plain_password: str) -> str:
    return _get_hasher().hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    if not password_hash or password_hash.startswith("!"):
        return False
    try:
        return _get_hasher().verify(plain_password, password_hash)
    except Exception:
        return False


def verify_dummy_password(plain_password: str) -> None:
    """Foydalanuvchi topilmaganda timing farqini kamaytirish uchun dummy tekshiruv."""
    global _DUMMY_HASH
    if _password_hasher is None:
        return
    if _DUMMY_HASH is None:
        _DUMMY_HASH = _password_hasher.hash("dummy-timing-guard-9f8e7d")
    try:
        _password_hasher.verify(plain_password, _DUMMY_HASH)
    except Exception:
        pass


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def set_csrf_cookie(response: Response, csrf_token: str) -> None:
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,  # type: ignore[arg-type]
        path="/",
        max_age=settings.session_ttl_hours * 3600,
    )


def set_auth_cookies(
    response: Response,
    session_token: str,
    csrf_token: str,
) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=session_token,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,  # type: ignore[arg-type]
        path="/",
        max_age=settings.session_ttl_hours * 3600,
    )
    set_csrf_cookie(response, csrf_token)


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite=settings.session_cookie_samesite,  # type: ignore[arg-type]
    )
    response.delete_cookie(
        key=settings.csrf_cookie_name,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=False,
        samesite=settings.session_cookie_samesite,  # type: ignore[arg-type]
    )


def get_client_ip(request: Request) -> str:
    peer_ip = request.client.host[:64] if (request.client and request.client.host) else "unknown"
    if (
        settings.trust_proxy_headers
        and settings.trusted_proxy_ips
        and peer_ip in settings.trusted_proxy_ips
    ):
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            first = forwarded.split(",")[0].strip()
            if first:
                return first[:64]
    return peer_ip


def build_rate_limit_keys(ip: str, email: str | None = None) -> list[str]:
    keys = [f"ip:{ip}"]
    if email:
        email_hash = hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()[:24]
        keys.append(f"login:{ip}:{email_hash}")
    return keys


def check_rate_limit(db: Session, keys: list[str]) -> None:
    now = utc_now()
    rows = list(
        db.scalars(select(AuthRateLimit).where(AuthRateLimit.scope_key.in_(keys))).all()
    )
    for row in rows:
        if row.blocked_until is not None:
            blocked_until = ensure_utc(row.blocked_until)
            if blocked_until > now:
                retry_after = max(1, int((blocked_until - now).total_seconds()))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Juda ko‘p urinish. Keyinroq qayta urinib ko‘ring.",
                    headers={"Retry-After": str(retry_after)},
                )


def _upsert_rate_limit_key(db: Session, key: str, now: datetime) -> None:
    window_delta = timedelta(seconds=settings.auth_rate_limit_window_seconds)
    block_delta = timedelta(seconds=settings.auth_rate_limit_block_seconds)

    for attempt in range(2):
        row = db.scalars(
            select(AuthRateLimit).where(AuthRateLimit.scope_key == key)
        ).first()
        if row is None:
            row = AuthRateLimit(
                scope_key=key,
                attempt_count=1,
                window_started_at=now,
                blocked_until=None,
            )
            db.add(row)
        else:
            window_start = ensure_utc(row.window_started_at)
            if now - window_start > window_delta:
                row.attempt_count = 1
                row.window_started_at = now
                row.blocked_until = None
            else:
                row.attempt_count += 1
                if row.attempt_count >= settings.auth_rate_limit_max_attempts:
                    row.blocked_until = now + block_delta
        try:
            db.commit()
            return
        except IntegrityError:
            db.rollback()
            if attempt == 1:
                raise


def record_failed_attempt(db: Session, keys: list[str]) -> None:
    now = utc_now()
    for key in keys:
        _upsert_rate_limit_key(db, key, now)


def reset_rate_limit(db: Session, keys: list[str]) -> None:
    rows = list(
        db.scalars(select(AuthRateLimit).where(AuthRateLimit.scope_key.in_(keys))).all()
    )
    for row in rows:
        db.delete(row)
    if rows:
        db.commit()
