import hashlib
import re
import uuid
from uuid import UUID
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from docx import Document
from docx.shared import Cm, Pt
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.assignments.models import Assignment
from app.modules.documents.models import GeneratedDocument
from app.modules.drafts.models import AssignmentDraft
from app.modules.files.service import delete_private_file

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@dataclass(frozen=True)
class DocxTemplateConfig:
    """
    Sodda tahrirlanadigan shablon sozlamalari.
    OTMga qarab o‘zgarishi mumkin; bitta formatni hamma uchun "GOST" deb qattiq bog‘lamaydi.
    """

    template_id: str = "default_editable_v1"
    font_name: str = "Times New Roman"
    body_font_size_pt: int = 12
    margin_cm: float = 2.5


def build_safe_docx_filename(course_name: str, title: str, version: int) -> str:
    date_str = datetime.now(timezone.utc).strftime("%Y%m%d")
    raw = f"{course_name}_{title}_v{version}_{date_str}"
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", raw).strip("_")
    cleaned = re.sub(r"_+", "_", cleaned)
    if not cleaned:
        cleaned = f"hujjat_v{version}_{date_str}"
    return f"{cleaned[:160]}.docx"


def render_draft_to_private_docx(
    course_name: str,
    draft_title: str,
    draft_version: int,
    sections: list[dict],
    unverified_sources_note: str | None = None,
    upload_dir: str | None = None,
    template: DocxTemplateConfig | None = None,
) -> tuple[str, str, int, str, str]:
    """
    Qoralamadan python-docx orqali DOCX fayl yaratadi va private papkada tasodifiy nom bilan saqlaydi.
    Qaytaradi: (stored_name, storage_path, size_bytes, sha256, template_id)
    """
    tpl = template or DocxTemplateConfig()
    doc = Document()

    for section in doc.sections:
        section.top_margin = Cm(tpl.margin_cm)
        section.bottom_margin = Cm(tpl.margin_cm)
        section.left_margin = Cm(tpl.margin_cm)
        section.right_margin = Cm(tpl.margin_cm)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = tpl.font_name
    normal_style.font.size = Pt(tpl.body_font_size_pt)

    # Sodda sarlavha bloki: faqat berilgan fan, nom va versiya (talaba/OTM/o‘qituvchi to‘qilmaydi)
    doc.add_heading(draft_title, level=0)
    meta_p = doc.add_paragraph(f"Fan: {course_name} | Qoralama versiyasi: v{draft_version}")
    meta_p.paragraph_format.space_after = Pt(12)

    for sec in sections:
        heading = str(sec.get("heading", "")).strip()
        content = str(sec.get("content", "")).strip()
        if heading:
            doc.add_heading(heading, level=1)
        if content:
            for para in content.split("\n\n"):
                if para.strip():
                    doc.add_paragraph(para.strip())

    if unverified_sources_note:
        doc.add_heading("Manbalar bo‘yicha eslatma", level=2)
        doc.add_paragraph(unverified_sources_note)

    base_dir = Path(upload_dir or settings.private_upload_dir).resolve() / "generated"
    base_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}.docx"
    target = (base_dir / stored_name).resolve()
    if target.parent != base_dir:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Noto‘g‘ri saqlash yo‘li.",
        )

    doc.save(str(target))

    # Yaratilgan DOCX qayta ochilishini tekshirish
    try:
        reopened = Document(str(target))
        if len(reopened.paragraphs) == 0:
            raise ValueError("DOCX bo‘sh")
    except Exception as exc:
        delete_private_file(str(target))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Yaratilgan DOCX faylni tekshirib bo‘lmadi: {exc}",
        ) from exc

    raw_bytes = target.read_bytes()
    sha256 = hashlib.sha256(raw_bytes).hexdigest()
    return stored_name, str(target), len(raw_bytes), sha256, tpl.template_id


def export_draft_to_docx(
    db: Session,
    assignment_id: UUID,
    draft_id: UUID,
) -> GeneratedDocument:
    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Topshiriq topilmadi",
        )

    draft = db.get(AssignmentDraft, draft_id)
    if draft is None or draft.assignment_id != assignment_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Qoralama topilmadi",
        )

    if draft.status != "draft_ready" or assignment.status not in (
        "draft_ready",
        "approved",
        "file_ready",
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "DOCX eksport qilish bloklandi: qoralama tayyor ('draft_ready') "
                f"holatida bo‘lishi kerak (hozirgi holat: {assignment.status})."
            ),
        )

    safe_name = build_safe_docx_filename(
        assignment.course_name,
        assignment.title,
        draft.version,
    )
    stored_name, storage_path, size_bytes, sha256, template_id = render_draft_to_private_docx(
        course_name=assignment.course_name,
        draft_title=draft.title,
        draft_version=draft.version,
        sections=draft.sections_json,
        unverified_sources_note=draft.unverified_sources_note,
    )

    record = GeneratedDocument(
        assignment_id=assignment.id,
        draft_id=draft.id,
        draft_version=draft.version,
        file_name=safe_name,
        stored_name=stored_name,
        storage_path=storage_path,
        mime_type=DOCX_MIME,
        size_bytes=size_bytes,
        sha256=sha256,
        template_id=template_id,
    )
    db.add(record)
    assignment.status = "file_ready"
    db.commit()
    db.refresh(record)
    return record


def list_generated_documents(
    db: Session,
    assignment_id: UUID,
) -> list[GeneratedDocument]:
    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Topshiriq topilmadi",
        )
    stmt = (
        select(GeneratedDocument)
        .where(GeneratedDocument.assignment_id == assignment_id)
        .order_by(GeneratedDocument.created_at.desc())
    )
    return list(db.scalars(stmt).all())
