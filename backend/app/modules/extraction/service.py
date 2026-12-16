import zipfile
from dataclasses import dataclass

from docx import Document
from pypdf import PdfReader

from app.core.config import settings

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@dataclass(frozen=True)
class ExtractResult:
    extract_status: str  # ready | text_not_found | limit_exceeded | password_required | failed
    extracted_text: str | None
    page_count: int | None
    extract_error: str | None


def extract_text_from_file(
    file_path: str,
    mime_type: str,
    max_pdf_pages: int | None = None,
    max_extracted_chars: int | None = None,
    max_docx_entries: int | None = None,
    max_docx_uncompressed_bytes: int | None = None,
) -> ExtractResult:
    """
    Fayldan matnni faqat lokal serverda ajratadi (AI/OCR/tashqi xizmatlarsiz).
    Xato holatda ham exception ko‘tarmasdan aniq status qaytaradi.
    """
    pages_limit = max_pdf_pages if max_pdf_pages is not None else settings.max_pdf_pages
    chars_limit = (
        max_extracted_chars if max_extracted_chars is not None else settings.max_extracted_chars
    )
    entries_limit = (
        max_docx_entries if max_docx_entries is not None else settings.max_docx_archive_entries
    )
    uncompressed_limit = (
        max_docx_uncompressed_bytes
        if max_docx_uncompressed_bytes is not None
        else settings.max_docx_uncompressed_bytes
    )

    if mime_type == PDF_MIME:
        return _extract_pdf(file_path, pages_limit, chars_limit)

    if mime_type == DOCX_MIME:
        return _extract_docx(file_path, entries_limit, uncompressed_limit, chars_limit)

    return ExtractResult(
        extract_status="failed",
        extracted_text=None,
        page_count=None,
        extract_error="Qo‘llab-quvvatlanmaydigan fayl turi.",
    )


def _extract_pdf(file_path: str, pages_limit: int, chars_limit: int) -> ExtractResult:
    try:
        reader = PdfReader(file_path)
    except Exception:
        return ExtractResult(
            extract_status="failed",
            extracted_text=None,
            page_count=None,
            extract_error="PDF faylni ochib bo‘lmadi (fayl buzilgan bo‘lishi mumkin).",
        )

    if reader.is_encrypted:
        try:
            decrypt_result = reader.decrypt("")
        except Exception:
            decrypt_result = 0
        if not decrypt_result:
            return ExtractResult(
                extract_status="password_required",
                extracted_text=None,
                page_count=None,
                extract_error="PDF fayl parol bilan himoyalangan.",
            )

    try:
        total_pages = len(reader.pages)
    except Exception:
        return ExtractResult(
            extract_status="failed",
            extracted_text=None,
            page_count=None,
            extract_error="PDF sahifalarini o‘qib bo‘lmadi.",
        )

    if total_pages > pages_limit:
        return ExtractResult(
            extract_status="limit_exceeded",
            extracted_text=None,
            page_count=total_pages,
            extract_error=f"PDF sahifalar soni {pages_limit} limitidan oshdi ({total_pages} sahifa).",
        )

    chunks: list[str] = []
    try:
        for page in reader.pages:
            text = (page.extract_text() or "").strip()
            if text:
                chunks.append(text)
    except Exception:
        return ExtractResult(
            extract_status="failed",
            extracted_text=None,
            page_count=total_pages,
            extract_error="PDF matnini ajratishda xatolik yuz berdi.",
        )

    full_text = "\n\n".join(chunks).strip()
    if not full_text:
        return ExtractResult(
            extract_status="text_not_found",
            extracted_text=None,
            page_count=total_pages,
            extract_error="PDF ichida matn topilmadi (skanerlangan yoki rasmli hujjat bo‘lishi mumkin).",
        )

    if len(full_text) > chars_limit:
        return ExtractResult(
            extract_status="limit_exceeded",
            extracted_text=None,
            page_count=total_pages,
            extract_error=f"Ajratilgan matn hajmi {chars_limit} belgidan oshdi ({len(full_text)} belgi).",
        )

    return ExtractResult(
        extract_status="ready",
        extracted_text=full_text,
        page_count=total_pages,
        extract_error=None,
    )


def _extract_docx(
    file_path: str,
    entries_limit: int,
    uncompressed_limit: int,
    chars_limit: int,
) -> ExtractResult:
    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            infos = zf.infolist()
            if len(infos) > entries_limit:
                return ExtractResult(
                    extract_status="limit_exceeded",
                    extracted_text=None,
                    page_count=None,
                    extract_error=f"DOCX ichidagi fayllar soni {entries_limit} limitidan oshdi.",
                )
            total_uncompressed = sum(info.file_size for info in infos)
            if total_uncompressed > uncompressed_limit:
                return ExtractResult(
                    extract_status="limit_exceeded",
                    extracted_text=None,
                    page_count=None,
                    extract_error="DOCX arxivining ochilgandagi umumiy hajmi ruxsat etilgan limitdan oshdi.",
                )
    except zipfile.BadZipFile:
        return ExtractResult(
            extract_status="failed",
            extracted_text=None,
            page_count=None,
            extract_error="DOCX fayli buzilgan yoki noto‘g‘ri ZIP tuzilmasida.",
        )
    except Exception:
        return ExtractResult(
            extract_status="failed",
            extracted_text=None,
            page_count=None,
            extract_error="DOCX arxivini tekshirishda xatolik yuz berdi.",
        )

    try:
        doc = Document(file_path)
    except Exception:
        return ExtractResult(
            extract_status="failed",
            extracted_text=None,
            page_count=None,
            extract_error="DOCX hujjatini ochib bo‘lmadi (fayl buzilgan bo‘lishi mumkin).",
        )

    parts: list[str] = []
    for paragraph in doc.paragraphs:
        txt = paragraph.text.strip()
        if txt:
            parts.append(txt)

    for table in doc.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if row_cells:
                parts.append(" | ".join(row_cells))

    full_text = "\n\n".join(parts).strip()
    if not full_text:
        return ExtractResult(
            extract_status="text_not_found",
            extracted_text=None,
            page_count=None,
            extract_error="DOCX hujjatida matn topilmadi.",
        )

    if len(full_text) > chars_limit:
        return ExtractResult(
            extract_status="limit_exceeded",
            extracted_text=None,
            page_count=None,
            extract_error=f"Ajratilgan matn hajmi {chars_limit} belgidan oshdi ({len(full_text)} belgi).",
        )

    return ExtractResult(
        extract_status="ready",
        extracted_text=full_text,
        page_count=None,
        extract_error=None,
    )
