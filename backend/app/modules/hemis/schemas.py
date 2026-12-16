from datetime import datetime
from pydantic import BaseModel, field_validator


class HemisSyncRequest(BaseModel):
    base_url: str = "https://student.adu.uz"
    login: str | None = None
    password: str | None = None
    skip_submitted: bool = True
    enable_auto_sync: bool = True
    sync_interval_minutes: int = 60

    @field_validator("base_url")
    @classmethod
    def clean_base_url(cls, v: str) -> str:
        cleaned = v.strip().rstrip("/")
        return cleaned or "https://student.adu.uz"

    @field_validator("login")
    @classmethod
    def clean_login(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None

    @field_validator("password")
    @classmethod
    def clean_password(cls, v: str | None) -> str | None:
        if v is None or not v:
            return None
        return v

    @field_validator("sync_interval_minutes")
    @classmethod
    def validate_interval(cls, v: int) -> int:
        if v < 15 or v > 1440:
            raise ValueError("Yangilash oralig‘i 15 dan 1440 daqiqagacha bo‘lishi kerak")
        return v


class HemisSyncResponse(BaseModel):
    base_url: str
    semesters_checked: list[str]
    created_count: int
    updated_count: int
    skipped_submitted_count: int
    files_imported_count: int
    skipped_files_count: int
    auto_sync_enabled: bool


class HemisConnectionOut(BaseModel):
    connected: bool
    base_url: str | None = None
    hemis_login: str | None = None
    auto_sync_enabled: bool = False
    sync_interval_minutes: int = 60
    skip_submitted: bool = True
    sync_status: str | None = None
    last_error: str | None = None
    last_synced_at: datetime | None = None
    next_sync_at: datetime | None = None


class HemisConnectionUpdate(BaseModel):
    auto_sync_enabled: bool | None = None
    sync_interval_minutes: int | None = None
    skip_submitted: bool | None = None

    @field_validator("sync_interval_minutes")
    @classmethod
    def validate_interval(cls, v: int | None) -> int | None:
        if v is None:
            return None
        if v < 15 or v > 1440:
            raise ValueError("Yangilash oralig‘i 15 dan 1440 daqiqagacha bo‘lishi kerak")
        return v


class HemisUploadRequest(BaseModel):
    document_id: str | None = None
    comment: str | None = None


class HemisUploadResponse(BaseModel):
    assignment_id: str
    external_id: str
    file_name: str
    status: str
    detail: str
