from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.modules.assignments.models import Assignment
from app.modules.auth.dependencies import get_owned_assignment, verify_csrf_and_origin
from app.modules.billing.dependencies import require_active_subscription
from app.modules.documents.models import GeneratedDocument
from app.modules.documents.schemas import GeneratedDocumentOut
from app.modules.documents.service import (
    export_draft_to_docx,
    list_generated_documents,
)

router = APIRouter(prefix="/api/v1/assignments", tags=["generated-documents"])


@router.get("/{assignment_id}/documents", response_model=list[GeneratedDocumentOut])
def get_assignment_documents(
    assignment: Assignment = Depends(get_owned_assignment),
    db: Session = Depends(get_db),
) -> list[GeneratedDocument]:
    return list_generated_documents(db, assignment.id)


@router.post(
    "/{assignment_id}/drafts/{draft_id}/export",
    response_model=GeneratedDocumentOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_and_origin), Depends(require_active_subscription)],
)
def export_assignment_draft(
    draft_id: UUID,
    assignment: Assignment = Depends(get_owned_assignment),
    db: Session = Depends(get_db),
) -> GeneratedDocument:
    return export_draft_to_docx(db=db, assignment_id=assignment.id, draft_id=draft_id)


@router.get("/{assignment_id}/documents/{document_id}/download")
def download_generated_document(
    document_id: UUID,
    assignment: Assignment = Depends(get_owned_assignment),
    db: Session = Depends(get_db),
) -> FileResponse:
    record = db.get(GeneratedDocument, document_id)
    if record is None or record.assignment_id != assignment.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hujjat topilmadi",
        )
    base_dir = Path(settings.private_upload_dir).resolve()
    file_path = Path(record.storage_path).resolve()
    if not file_path.is_relative_to(base_dir):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hujjat topilmadi",
        )
    if not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hujjat fayli saqlash joyida topilmadi",
        )
    return FileResponse(
        path=str(file_path),
        media_type=record.mime_type,
        filename=record.file_name,
    )
