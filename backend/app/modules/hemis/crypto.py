import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, status

from app.core.config import settings


def _get_fernet() -> Fernet:
    secret = settings.hemis_token_secret.strip()
    if not secret:
        if settings.app_env == "production":
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Production muhitida HEMIS_TOKEN_SECRET sozlanishi shart.",
            )
        secret = "hemis-yordamchi-local-dev-secret"
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode("utf-8")).digest())
    return Fernet(key)


def encrypt_hemis_token(raw_token: str) -> str:
    return _get_fernet().encrypt(raw_token.encode("utf-8")).decode("utf-8")


def decrypt_hemis_token(encrypted_token: str) -> str | None:
    try:
        return _get_fernet().decrypt(encrypted_token.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None
