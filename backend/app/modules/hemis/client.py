import ipaddress
import re
from urllib.parse import urlparse

import httpx
from fastapi import HTTPException, status

from app.core.config import settings

_SAFE_UZ_HOST_RE = re.compile(r"^[a-z0-9.-]+\.uz$")


def _root_domain(host: str) -> str:
    parts = host.split(".")
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return host


def validate_hemis_base_url(raw_url: str) -> tuple[str, str]:
    parsed = urlparse(raw_url.strip())
    if parsed.scheme != "https" or not parsed.hostname:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="HEMIS manzili https:// bilan boshlanishi shart",
        )
    if parsed.username or parsed.password or parsed.port not in (None, 443):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="HEMIS manzili formati noto‘g‘ri",
        )
    host = parsed.hostname.lower()
    try:
        ipaddress.ip_address(host)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="IP manzilga to‘g‘ridan-to‘g‘ri ulanish taqiqlangan",
        )
    except ValueError:
        pass

    if not _SAFE_UZ_HOST_RE.match(host) or not (
        host.startswith("student.") or host.startswith("hemis.")
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Faqat rasmiy OTM HEMIS manzillari (masalan, https://student.adu.uz) qo‘llab-quvvatlanadi",
        )

    return f"https://{host}", host


def validate_hemis_file_url(raw_url: str, base_host: str) -> str | None:
    parsed = urlparse(raw_url.strip())
    if parsed.scheme != "https" or not parsed.hostname:
        return None
    if parsed.username or parsed.password or parsed.port not in (None, 443):
        return None
    host = parsed.hostname.lower()
    if not _SAFE_UZ_HOST_RE.match(host):
        return None
    if _root_domain(host) != _root_domain(base_host) and not host.endswith(".hemis.uz"):
        return None
    return raw_url.strip()


class HemisTokenExpiredError(HTTPException):
    def __init__(self) -> None:
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="HEMIS sessiyasi tugadi. Qayta ulaning.",
        )


class HemisClient:
    def __init__(self, base_url: str, timeout_seconds: float = 15.0) -> None:
        self.base_url, self.base_host = validate_hemis_base_url(base_url)
        self.timeout_seconds = timeout_seconds

    async def login(self, login: str, password: str) -> str:
        url = f"{self.base_url}/rest/v1/auth/login"
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds,
                follow_redirects=False,
            ) as client:
                resp = await client.post(
                    url,
                    data={"login": login, "password": password},
                )
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"HEMIS serveriga ulanib bo‘lmadi: {type(exc).__name__}",
            ) from exc

        if resp.status_code == 401:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="HEMIS login yoki paroli noto‘g‘ri.",
            )
        if resp.status_code == 403:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="HEMIS serveri so‘rovni blokladi (403).",
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"HEMIS login xatosi (HTTP {resp.status_code}).",
            )

        try:
            payload = resp.json()
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="HEMIS serveridan kutilmagan javob keldi.",
            ) from exc

        token = ((payload.get("data") or {}).get("token")) if isinstance(payload, dict) else None
        if not token or not isinstance(token, str):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="HEMIS tokeni olinmadi. Login yoki parolni tekshiring.",
            )
        return token

    async def fetch_semesters(self, token: str) -> list[str]:
        url = f"{self.base_url}/rest/v1/education/subject-list"
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds,
                follow_redirects=False,
            ) as client:
                resp = await client.get(
                    url,
                    headers={"Authorization": f"Bearer {token}"},
                )
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"HEMIS fanlar ro‘yxatini olishda xato: {type(exc).__name__}",
            ) from exc

        if resp.status_code == 401:
            raise HemisTokenExpiredError()
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"HEMIS fanlar ro‘yxati xatosi (HTTP {resp.status_code}).",
            )

        payload = resp.json()
        items = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            return []

        semesters: list[str] = []
        seen: set[str] = set()
        for entry in items:
            if not isinstance(entry, dict):
                continue
            sem = entry.get("_semester")
            if sem is None and isinstance(entry.get("curriculumSubject"), dict):
                sem = entry["curriculumSubject"].get("_semester")
            if sem is not None:
                sem_str = str(sem).strip()
                if sem_str and sem_str not in seen:
                    seen.add(sem_str)
                    semesters.append(sem_str)

        return sorted(semesters, reverse=True)

    async def fetch_tasks(self, token: str, semester: str) -> list[dict]:
        url = f"{self.base_url}/rest/v1/education/task-list"
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds,
                follow_redirects=False,
            ) as client:
                resp = await client.get(
                    url,
                    params={"semester": semester},
                    headers={"Authorization": f"Bearer {token}"},
                )
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"HEMIS topshiriqlarni olishda xato: {type(exc).__name__}",
            ) from exc

        if resp.status_code == 401:
            raise HemisTokenExpiredError()
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"HEMIS topshiriqlar xatosi (HTTP {resp.status_code}).",
            )

        payload = resp.json()
        items = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            return []
        return [item for item in items if isinstance(item, dict)]

    async def download_file(self, raw_url: str, token: str) -> bytes | None:
        safe_url = validate_hemis_file_url(raw_url, self.base_host)
        if not safe_url:
            return None

        max_bytes = settings.max_upload_size_bytes
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds,
                follow_redirects=False,
            ) as client:
                async with client.stream(
                    "GET",
                    safe_url,
                    headers={"Authorization": f"Bearer {token}"},
                ) as resp:
                    if resp.status_code >= 400:
                        return None
                    chunks: list[bytes] = []
                    total = 0
                    async for chunk in resp.aiter_bytes():
                        total += len(chunk)
                        if total > max_bytes:
                            return None
                        chunks.append(chunk)
                    return b"".join(chunks)
        except httpx.HTTPError:
            return None

    async def upload_task_file(
        self,
        token: str,
        task_id: str,
        file_name: str,
        file_bytes: bytes,
        mime_type: str,
        comment: str | None = None,
    ) -> dict:
        url = f"{self.base_url}/rest/v1/education/task-upload"
        data = {"comment": comment} if comment else {}
        files = {"files[]": (file_name, file_bytes, mime_type)}
        try:
            async with httpx.AsyncClient(
                timeout=30.0,
                follow_redirects=False,
            ) as client:
                resp = await client.post(
                    url,
                    params={"task": task_id},
                    headers={"Authorization": f"Bearer {token}"},
                    data=data,
                    files=files,
                )
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"HEMIS’ga fayl yuklashda tarmoq xatosi: {type(exc).__name__}",
            ) from exc

        if resp.status_code == 401:
            raise HemisTokenExpiredError()

        try:
            payload = resp.json()
        except ValueError:
            payload = {}

        if resp.status_code >= 400 or (isinstance(payload, dict) and payload.get("success") is False):
            err_msg = (
                payload.get("error")
                if isinstance(payload, dict) and payload.get("error")
                else f"HEMIS yuklash xatosi (HTTP {resp.status_code})."
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(err_msg),
            )

        return payload if isinstance(payload, dict) else {"success": True}
