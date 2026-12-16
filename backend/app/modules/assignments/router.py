from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.modules.assignments.models import Assignment
from app.modules.assignments.schemas import (
    AssignmentCreate,
    AssignmentOut,
    AssignmentUpdate,
)
from app.modules.auth.dependencies import (
    get_current_user,
    get_owned_assignment,
    verify_csrf_and_origin,
)
from app.modules.auth.models import User
from app.modules.files.cleanup import enqueue_file_cleanups
from app.modules.reminders.service import sync_assignment_reminders

router = APIRouter(prefix="/api/v1/assignments", tags=["assignments"])


@router.get("", response_model=list[AssignmentOut])
def list_assignments(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Assignment]:
    stmt = (
        select(Assignment)
        .options(selectinload(Assignment.files))
        .where(Assignment.user_id == current_user.id)
        .order_by(Assignment.deadline_at.asc(), Assignment.created_at.desc())
    )
    return list(db.scalars(stmt).all())


@router.post(
    "",
    response_model=AssignmentOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def create_assignment(
    payload: AssignmentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Assignment:
    item = Assignment(
        user_id=current_user.id,
        course_name=payload.course_name,
        title=payload.title,
        instructions=payload.instructions,
        deadline_at=payload.deadline_at,
        status=payload.status,
    )
    db.add(item)
    db.flush()
    sync_assignment_reminders(db, item)
    db.commit()
    db.refresh(item)
    return item


@router.get("/{assignment_id}", response_model=AssignmentOut)
def get_assignment(
    assignment_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Assignment:
    stmt = (
        select(Assignment)
        .options(selectinload(Assignment.files))
        .where(
            Assignment.id == assignment_id,
            Assignment.user_id == current_user.id,
        )
    )
    item = db.scalars(stmt).first()
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Topshiriq topilmadi",
        )
    return item


@router.patch(
    "/{assignment_id}",
    response_model=AssignmentOut,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def update_assignment(
    payload: AssignmentUpdate,
    item: Assignment = Depends(get_owned_assignment),
    db: Session = Depends(get_db),
) -> Assignment:
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(item, field, value)

    if "deadline_at" in updates or "status" in updates:
        db.flush()
        sync_assignment_reminders(db, item)

    db.commit()
    db.refresh(item)
    return item


@router.delete(
    "/{assignment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def delete_assignment(
    item: Assignment = Depends(get_owned_assignment),
    db: Session = Depends(get_db),
) -> Response:
    stmt = (
        select(Assignment)
        .options(
            selectinload(Assignment.files),
            selectinload(Assignment.generated_documents),
        )
        .where(Assignment.id == item.id)
    )
    loaded = db.scalars(stmt).first()
    file_paths = []
    if loaded is not None:
        file_paths = [f.storage_path for f in loaded.files] + [
            d.storage_path for d in loaded.generated_documents
        ]
        enqueue_file_cleanups(db, file_paths)
        db.delete(loaded)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
