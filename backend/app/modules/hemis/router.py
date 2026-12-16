from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.assignments.models import Assignment
from app.modules.auth.dependencies import get_current_user, get_owned_assignment, verify_csrf_and_origin
from app.modules.billing.dependencies import require_active_subscription
from app.modules.auth.models import User
from app.modules.hemis.schemas import (
    HemisConnectionOut,
    HemisConnectionUpdate,
    HemisSyncRequest,
    HemisSyncResponse,
    HemisUploadRequest,
    HemisUploadResponse,
)
from app.modules.hemis.service import (
    delete_hemis_connection,
    get_hemis_connection,
    sync_hemis_tasks,
    update_hemis_connection,
    upload_document_to_hemis,
)

router = APIRouter(prefix="/api/v1/hemis", tags=["hemis"])


@router.get("/connection", response_model=HemisConnectionOut)
def read_hemis_connection(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HemisConnectionOut:
    return get_hemis_connection(db=db, user_id=current_user.id)


@router.post(
    "/sync",
    response_model=HemisSyncResponse,
    dependencies=[Depends(verify_csrf_and_origin), Depends(require_active_subscription)],
)
async def sync_hemis(
    payload: HemisSyncRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HemisSyncResponse:
    return await sync_hemis_tasks(db=db, user=current_user, payload=payload)


@router.patch(
    "/connection",
    response_model=HemisConnectionOut,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def patch_hemis_connection(
    payload: HemisConnectionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HemisConnectionOut:
    return update_hemis_connection(db=db, user_id=current_user.id, payload=payload)


@router.delete(
    "/connection",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(verify_csrf_and_origin)],
)
def remove_hemis_connection(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    delete_hemis_connection(db=db, user_id=current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/assignments/{assignment_id}/upload",
    response_model=HemisUploadResponse,
    dependencies=[Depends(verify_csrf_and_origin), Depends(require_active_subscription)],
)
async def upload_to_hemis(
    payload: HemisUploadRequest | None = None,
    assignment: Assignment = Depends(get_owned_assignment),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HemisUploadResponse:
    req = payload or HemisUploadRequest()
    return await upload_document_to_hemis(
        db=db,
        user=current_user,
        assignment=assignment,
        document_id=req.document_id,
        comment=req.comment,
    )
