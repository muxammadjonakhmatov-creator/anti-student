import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings, validate_production_config
from app.core.database import (
    check_database_connection,
    get_session_factory,
    verify_sqlalchemy_ready,
)
from app.modules.analysis.router import router as analysis_router
from app.modules.analysis.service import recover_stale_ai_reservations
from app.modules.assignments.router import router as assignments_router
from app.modules.auth.router import router as auth_router
from app.modules.billing.router import router as billing_router
from app.modules.documents.router import router as documents_router
from app.modules.drafts.router import router as drafts_router
from app.modules.files.cleanup import process_pending_file_cleanups
from app.modules.files.router import router as files_router
from app.modules.hemis.router import router as hemis_router
from app.modules.hemis.service import process_due_hemis_syncs
from app.modules.reminders.router import router as reminders_router
from app.modules.reminders.service import process_due_reminders

logger = logging.getLogger("hemis.startup")


def _run_maintenance_batch_sync() -> tuple[int, int, int]:
    db = get_session_factory()()
    try:
        cleaned = process_pending_file_cleanups(db)
        triggered = process_due_reminders(db)
        recovered = recover_stale_ai_reservations(db)
        return cleaned, triggered, recovered
    finally:
        db.close()


async def _run_hemis_sync_batch() -> int:
    db = get_session_factory()()
    try:
        return await process_due_hemis_syncs(db)
    finally:
        db.close()


async def _maintenance_loop(stop_event: asyncio.Event) -> None:
    interval = max(5, settings.file_cleanup_interval_seconds)
    while not stop_event.is_set():
        try:
            await asyncio.to_thread(_run_maintenance_batch_sync)
            await _run_hemis_sync_batch()
        except Exception as exc:
            logger.warning("Fon vazifasida xato: %s", type(exc).__name__)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            continue


@asynccontextmanager
async def lifespan(_app: FastAPI):
    validate_production_config()

    db_ready = False
    try:
        verify_sqlalchemy_ready()
        db_ready = True
    except Exception as exc:
        if settings.app_env == "production":
            raise
        logger.warning("Startup DB tekshiruvi muvaffaqiyatsiz: %s", type(exc).__name__)

    stop_event = asyncio.Event()
    maintenance_task: asyncio.Task | None = None
    if db_ready:
        maintenance_task = asyncio.create_task(_maintenance_loop(stop_event))

    try:
        yield
    finally:
        if maintenance_task is not None:
            stop_event.set()
            try:
                await maintenance_task
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="HEMIS topshiriqlarini kuzatish va tayyorlash uchun PWA backend",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    messages: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(part) for part in err.get("loc", []) if part != "body")
        err_type = err.get("type", "")
        if "datetime" in err_type:
            messages.append(f"{loc or 'deadline_at'}: Sana va vaqt formati noto‘g‘ri")
        elif "uuid" in err_type:
            messages.append("Topshiriq ID formati noto‘g‘ri")
        else:
            msg = err.get("msg", "Noto‘g‘ri qiymat").replace("Value error, ", "")
            messages.append(f"{loc}: {msg}" if loc else msg)

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "detail": "; ".join(messages) if messages else "Kiritilgan ma’lumotlar noto‘g‘ri",
            "errors": exc.errors(),
        },
    )


app.include_router(auth_router)
app.include_router(billing_router)
app.include_router(assignments_router)
app.include_router(files_router)
app.include_router(analysis_router)
app.include_router(drafts_router)
app.include_router(documents_router)
app.include_router(reminders_router)
app.include_router(hemis_router)


@app.get("/health", tags=["system"])
def health_check() -> dict:
    db_status = check_database_connection()
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "database": db_status,
    }
