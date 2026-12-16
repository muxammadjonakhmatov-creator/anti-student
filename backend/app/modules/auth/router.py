from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.modules.assignments.models import Assignment
from app.modules.auth.dependencies import get_current_user, verify_csrf_and_origin
from app.modules.auth.models import AuthActionToken, User, UserSession
from app.modules.auth.schemas import (
    AuthResponse,
    CsrfResponse,
    DeleteAccountRequest,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    UpdateProfileRequest,
    UserOut,
    VerifyEmailRequest,
)
from app.modules.auth.security import (
    build_rate_limit_keys,
    check_rate_limit,
    clear_auth_cookies,
    ensure_utc,
    generate_csrf_token,
    generate_session_token,
    get_client_ip,
    hash_password,
    hash_session_token,
    record_failed_attempt,
    reset_rate_limit,
    set_auth_cookies,
    set_csrf_cookie,
    utc_now,
    verify_dummy_password,
    verify_password,
)
from app.modules.documents.models import GeneratedDocument
from app.modules.email.provider import (
    EmailPayload,
    build_action_fragment_link,
    get_email_provider,
)
from app.modules.files.cleanup import (
    enqueue_file_cleanups,
)
from app.modules.files.models import AssignmentFile

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _create_user_session(db: Session, user: User) -> str:
    raw_token = generate_session_token()
    session = UserSession(
        user_id=user.id,
        token_hash=hash_session_token(raw_token),
        expires_at=utc_now() + timedelta(hours=settings.session_ttl_hours),
    )
    db.add(session)
    db.commit()
    return raw_token


def _issue_action_token(
    db: Session,
    user: User,
    purpose: str,
    ttl: timedelta,
) -> str:
    now = utc_now()
    # Avvalgi ishlatilmagan tokenlarni bekor qilish (bir martalik nazorat)
    old_tokens = list(
        db.scalars(
            select(AuthActionToken).where(
                AuthActionToken.user_id == user.id,
                AuthActionToken.purpose == purpose,
                AuthActionToken.used_at.is_(None),
            )
        ).all()
    )
    for tok in old_tokens:
        tok.used_at = now

    raw_token = generate_session_token()
    db.add(
        AuthActionToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=hash_session_token(raw_token),
            expires_at=now + ttl,
        )
    )
    db.commit()
    return raw_token


def _send_verification_email(user: User, raw_token: str) -> None:
    link = build_action_fragment_link("verify_token", raw_token)
    get_email_provider().send_email(
        EmailPayload(
            to_email=user.email,
            subject="HEMIS Yordamchi — E-mailni tasdiqlash",
            text_body=(
                "Ro‘yxatdan o‘tishni yakunlash uchun quyidagi havolani oching:\n\n"
                f"{link}\n\n"
                f"Havola {settings.email_verify_ttl_hours} soat davomida amal qiladi."
            ),
        )
    )


def _send_password_reset_email(user: User, raw_token: str) -> None:
    link = build_action_fragment_link("reset_token", raw_token)
    get_email_provider().send_email(
        EmailPayload(
            to_email=user.email,
            subject="HEMIS Yordamchi — Parolni tiklash",
            text_body=(
                "Parolingizni tiklash uchun quyidagi havolani oching:\n\n"
                f"{link}\n\n"
                f"Havola {settings.password_reset_ttl_minutes} daqiqa davomida amal qiladi."
            ),
        )
    )


@router.get("/csrf", response_model=CsrfResponse)
def get_csrf_token(request: Request, response: Response) -> CsrfResponse:
    existing = request.cookies.get(settings.csrf_cookie_name)
    token = existing if existing and len(existing) >= 16 else generate_csrf_token()
    set_csrf_cookie(response, token)
    return CsrfResponse(csrf_token=token)


@router.post(
    "/register",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> MessageResponse:
    ip = get_client_ip(request)
    rate_keys = build_rate_limit_keys(ip, payload.email)
    check_rate_limit(db, rate_keys)
    record_failed_attempt(db, rate_keys)

    existing = db.scalars(select(User).where(User.email == payload.email)).first()
    if existing is None:
        user = User(
            email=payload.email,
            full_name=payload.full_name,
            timezone=settings.default_timezone,
            password_hash=hash_password(payload.password),
            is_active=True,
            email_verified_at=None,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        raw_token = _issue_action_token(
            db,
            user,
            purpose="verify_email",
            ttl=timedelta(hours=settings.email_verify_ttl_hours),
        )
        _send_verification_email(user, raw_token)

    return MessageResponse(
        detail="Ro‘yxatdan o‘tish so‘rovi qabul qilindi. Agar e-mail manzil yaroqli bo‘lsa, tasdiqlash havolasi yuborildi."
    )


@router.post(
    "/resend-verification",
    response_model=MessageResponse,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> MessageResponse:
    ip = get_client_ip(request)
    rate_keys = build_rate_limit_keys(ip, payload.email)
    check_rate_limit(db, rate_keys)
    record_failed_attempt(db, rate_keys)

    user = db.scalars(select(User).where(User.email == payload.email)).first()
    if user is not None and user.is_active and user.email_verified_at is None:
        raw_token = _issue_action_token(
            db,
            user,
            purpose="verify_email",
            ttl=timedelta(hours=settings.email_verify_ttl_hours),
        )
        _send_verification_email(user, raw_token)

    return MessageResponse(
        detail="Agar hisob tasdiqlanmagan bo‘lsa, yangi tasdiqlash havolasi yuborildi."
    )


@router.post(
    "/verify-email",
    response_model=MessageResponse,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def verify_email(
    payload: VerifyEmailRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> MessageResponse:
    ip = get_client_ip(request)
    ip_keys = build_rate_limit_keys(ip)
    check_rate_limit(db, ip_keys)

    token_hash = hash_session_token(payload.token.strip())
    token_row = db.scalars(
        select(AuthActionToken).where(
            AuthActionToken.token_hash == token_hash,
            AuthActionToken.purpose == "verify_email",
        )
    ).first()
    now = utc_now()

    if (
        token_row is None
        or token_row.used_at is not None
        or ensure_utc(token_row.expires_at) <= now
    ):
        record_failed_attempt(db, ip_keys)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tasdiqlash havolasi yaroqsiz yoki muddati tugagan",
        )

    user = db.get(User, token_row.user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tasdiqlash havolasi yaroqsiz yoki muddati tugagan",
        )

    token_row.used_at = now
    if user.email_verified_at is None:
        user.email_verified_at = now
    db.commit()

    return MessageResponse(detail="E-mail muvaffaqiyatli tasdiqlandi. Endi tizimga kirishingiz mumkin.")


@router.post(
    "/login",
    response_model=AuthResponse,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    ip = get_client_ip(request)
    rate_keys = build_rate_limit_keys(ip, payload.email)
    check_rate_limit(db, rate_keys)

    user = db.scalars(select(User).where(User.email == payload.email)).first()
    if user is None or not user.is_active or user.email_verified_at is None:
        verify_dummy_password(payload.password)
        record_failed_attempt(db, rate_keys)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email yoki parol noto‘g‘ri, yoki hisob tasdiqlanmagan",
        )

    if not verify_password(payload.password, user.password_hash):
        record_failed_attempt(db, rate_keys)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email yoki parol noto‘g‘ri, yoki hisob tasdiqlanmagan",
        )

    reset_rate_limit(db, [k for k in rate_keys if k.startswith("login:")])
    session_token = _create_user_session(db, user)
    csrf_token = generate_csrf_token()
    set_auth_cookies(response, session_token=session_token, csrf_token=csrf_token)
    return AuthResponse(user=UserOut.model_validate(user), csrf_token=csrf_token)


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> MessageResponse:
    ip = get_client_ip(request)
    rate_keys = build_rate_limit_keys(ip, payload.email)
    check_rate_limit(db, rate_keys)
    record_failed_attempt(db, rate_keys)

    user = db.scalars(select(User).where(User.email == payload.email)).first()
    if user is not None and user.is_active and user.email_verified_at is not None:
        raw_token = _issue_action_token(
            db,
            user,
            purpose="reset_password",
            ttl=timedelta(minutes=settings.password_reset_ttl_minutes),
        )
        _send_password_reset_email(user, raw_token)

    return MessageResponse(
        detail="Agar e-mail tizimda mavjud va tasdiqlangan bo‘lsa, parolni tiklash havolasi yuborildi."
    )


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> MessageResponse:
    ip = get_client_ip(request)
    ip_keys = build_rate_limit_keys(ip)
    check_rate_limit(db, ip_keys)

    token_hash = hash_session_token(payload.token.strip())
    token_row = db.scalars(
        select(AuthActionToken).where(
            AuthActionToken.token_hash == token_hash,
            AuthActionToken.purpose == "reset_password",
        )
    ).first()
    now = utc_now()

    if (
        token_row is None
        or token_row.used_at is not None
        or ensure_utc(token_row.expires_at) <= now
    ):
        record_failed_attempt(db, ip_keys)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Parolni tiklash havolasi yaroqsiz yoki muddati tugagan",
        )

    user = db.get(User, token_row.user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Parolni tiklash havolasi yaroqsiz yoki muddati tugagan",
        )

    user.password_hash = hash_password(payload.new_password)
    token_row.used_at = now

    # Barcha faol sessiyalarni bekor qilish
    active_sessions = list(
        db.scalars(
            select(UserSession).where(
                UserSession.user_id == user.id,
                UserSession.revoked_at.is_(None),
            )
        ).all()
    )
    for sess in active_sessions:
        sess.revoked_at = now

    db.commit()
    return MessageResponse(detail="Parol yangilandi. Barcha eski sessiyalar bekor qilindi.")


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> Response:
    raw_token = request.cookies.get(settings.session_cookie_name)
    if raw_token:
        token_hash = hash_session_token(raw_token)
        session = db.scalars(
            select(UserSession).where(UserSession.token_hash == token_hash)
        ).first()
        if session is not None and session.revoked_at is None:
            session.revoked_at = utc_now()
            db.commit()

    clear_auth_cookies(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.patch(
    "/me",
    response_model=UserOut,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def update_me(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(current_user, field, value)
    if not current_user.timezone:
        current_user.timezone = settings.default_timezone
    db.commit()
    db.refresh(current_user)
    return current_user


@router.delete(
    "/me",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def delete_account(
    payload: DeleteAccountRequest,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    ip = get_client_ip(request)
    rate_keys = build_rate_limit_keys(ip, current_user.email)
    check_rate_limit(db, rate_keys)

    if not verify_password(payload.password, current_user.password_hash):
        record_failed_attempt(db, rate_keys)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Joriy parol noto‘g‘ri",
        )

    # Foydalanuvchining barcha fayl va generatsiya qilingan DOCX yo‘llarini outboxga yozish
    assignment_ids = list(
        db.scalars(
            select(Assignment.id).where(Assignment.user_id == current_user.id)
        ).all()
    )
    storage_paths: list[str] = []
    if assignment_ids:
        upload_paths = list(
            db.scalars(
                select(AssignmentFile.storage_path).where(
                    AssignmentFile.assignment_id.in_(assignment_ids)
                )
            ).all()
        )
        doc_paths = list(
            db.scalars(
                select(GeneratedDocument.storage_path).where(
                    GeneratedDocument.assignment_id.in_(assignment_ids)
                )
            ).all()
        )
        storage_paths.extend(upload_paths)
        storage_paths.extend(doc_paths)

    enqueue_file_cleanups(db, storage_paths)
    db.delete(current_user)
    db.commit()

    clear_auth_cookies(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
