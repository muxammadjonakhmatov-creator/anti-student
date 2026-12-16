from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.assignments.models import Assignment
from app.modules.auth.dependencies import get_owned_assignment, verify_csrf_and_origin
from app.modules.extraction.service import extract_text_from_file
from app.modules.files.cleanup import enqueue_file_cleanups
from app.modules.files.models import AssignmentFile
from app.modules.files.schemas import AssignmentFileOut, AssignmentFileTextOut
from app.modules.files.service import (
    save_private_file,
    validate_file_content,
)

router = APIRouter(prefix="/api/v1/assignments", tags=["assignment-files"])


@router.get("/{assignment_id}/files", response_model=list[AssignmentFileOut])
def list_assignment_files(
    assignment: Assignment = Depends(get_owned_assignment),
    db: Session = Depends(get_db),
) -> list[AssignmentFile]:
    stmt = (
        select(AssignmentFile)
        .where(AssignmentFile.assignment_id == assignment.id)
        .order_by(AssignmentFile.created_at.desc())
    )
    return list(db.scalars(stmt).all())


@router.post(
    "/{assignment_id}/files",
    response_model=AssignmentFileOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_and_origin)],
)
async def upload_assignment_file(
    assignment: Assignment = Depends(get_owned_assignment),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> AssignmentFile:
    content = await file.read()
    sanitized_name, ext, canonical_mime = validate_file_content(
        filename=file.filename,
        content_type=file.content_type,
        content=content,
    )
    stored_name, storage_path, sha256 = save_private_file(content=content, ext=ext)

    # Extraction xatosi yuklangan faylni o‘chirmaydi: natija qanday bo‘lmasin DBda saqlanadi.
    extraction = extract_text_from_file(storage_path, canonical_mime)

    record = AssignmentFile(
        assignment_id=assignment.id,
        original_name=sanitized_name,
        stored_name=stored_name,
        storage_path=storage_path,
        mime_type=canonical_mime,
        size_bytes=len(content),
        sha256=sha256,
        extract_status=extraction.extract_status,
        extracted_text=extraction.extracted_text,
        page_count=extraction.page_count,
        extract_error=extraction.extract_error,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get(
    "/{assignment_id}/files/{file_id}/text",
    response_model=AssignmentFileTextOut,
)
def get_assignment_file_text(
    file_id: UUID,
    assignment: Assignment = Depends(get_owned_assignment),
    db: Session = Depends(get_db),
) -> AssignmentFile:
    record = db.get(AssignmentFile, file_id)
    if record is None or record.assignment_id != assignment.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Biriktirilgan fayl topilmadi",
        )
    return record


@router.delete(
    "/{assignment_id}/files/{file_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def delete_assignment_file(
    file_id: UUID,
    assignment: Assignment = Depends(get_owned_assignment),
    db: Session = Depends(get_db),
) -> Response:
    record = db.get(AssignmentFile, file_id)
    if record is None or record.assignment_id != assignment.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Biriktirilgan fayl topilmadi",
        )

    storage_path = record.storage_path
    enqueue_file_cleanups(db, [storage_path])
    db.delete(record)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
