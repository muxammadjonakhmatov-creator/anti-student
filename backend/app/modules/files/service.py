import hashlib
import io
import re
import uuid
import zipfile
from pathlib import Path

from fastapi import HTTPException, status

from app.core.config import settings

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

ALLOWED_EXTENSIONS = {".pdf": PDF_MIME, ".docx": DOCX_MIME}
ALLOWED_MIMES = {
    PDF_MIME,
    DOCX_MIME,
    "application/octet-stream",  # ayrim brauzerlar uchun; magic-bytes albatta tekshiriladi
    "",
}


def sanitize_filename(raw_name: str | None) -> str:
    base = Path(raw_name or "fayl").name
    cleaned = re.sub(r"[^A-Za-z0-9._\-\s]", "_", base).strip()
    cleaned = re.sub(r"\s+", "_", cleaned)
    if not cleaned or cleaned in {".", ".."}:
        return "hujjat"
    return cleaned[:200]


def validate_file_content(
    filename: str | None,
    content_type: str | None,
    content: bytes,
    max_bytes: int | None = None,
) -> tuple[str, str, str]:
    """
    Fayl kengaytmasi, MIME turi, magic bytes va hajmini tekshiradi.
    Qaytaradi: (sanitized_name, ext, canonical_mime_type)
    """
    limit = max_bytes if max_bytes is not None else settings.max_upload_size_bytes
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bo‘sh fayl yuklab bo‘lmaydi.",
        )

    if len(content) > limit:
        max_mb = round(limit / (1024 * 1024), 1)
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Fayl hajmi {max_mb} MB limitidan oshmasligi kerak.",
        )

    sanitized_name = sanitize_filename(filename)
    ext = Path(sanitized_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Faqat .pdf va .docx formatidagi fayllar qabul qilinadi.",
        )

    if content_type and content_type.lower() not in ALLOWED_MIMES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Faylning MIME turi ruxsat etilmagan (faqat PDF yoki DOCX).",
        )

    if ext == ".pdf":
        if not content.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Fayl haqiqiy PDF hujjat emas (imzo mos kelmadi).",
            )
        return sanitized_name, ext, PDF_MIME

    # DOCX tekshiruvi: ZIP imzosi va ichida word/document.xml mavjudligi
    if not content.startswith(b"PK\x03\x04"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Fayl haqiqiy DOCX hujjat emas.",
        )
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            if "word/document.xml" not in zf.namelist():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="DOCX fayl tuzilmasi noto‘g‘ri.",
                )
    except zipfile.BadZipFile:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="DOCX fayli buzilgan yoki noto‘g‘ri formatda.",
        )

    return sanitized_name, ext, DOCX_MIME


def save_private_file(
    content: bytes,
    ext: str,
    upload_dir: str | None = None,
) -> tuple[str, str, str]:
    """
    Faylni tasodifiy nom bilan private papkaga saqlaydi.
    Qaytaradi: (stored_name, relative_storage_path, sha256)
    """
    base_dir = Path(upload_dir or settings.private_upload_dir).resolve()
    base_dir.mkdir(parents=True, exist_ok=True)

    stored_name = f"{uuid.uuid4().hex}{ext}"
    target = (base_dir / stored_name).resolve()
    if target.parent != base_dir:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Noto‘g‘ri saqlash yo‘li.",
        )

    target.write_bytes(content)
    sha256 = hashlib.sha256(content).hexdigest()
    return stored_name, str(target), sha256


def delete_private_file(storage_path: str) -> None:
    try:
        path = Path(storage_path)
        if path.is_file():
            path.unlink()
    except OSError:
        pass
