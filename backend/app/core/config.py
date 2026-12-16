import os
from dataclasses import dataclass
from dotenv import load_dotenv

from app.modules.ai.pricing import (
    ALLOWED_THINKING_LEVELS,
    compute_worst_case_cost_usd,
    get_model_pricing,
)

load_dotenv()


def _resolve_cookie_secure() -> bool:
    raw = os.getenv("SESSION_COOKIE_SECURE", "").strip().lower()
    if raw in ("true", "1", "yes"):
        return True
    if raw in ("false", "0", "no"):
        return False
    return os.getenv("APP_ENV", "development").strip().lower() == "production"


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "HEMIS Yordamchi")
    app_env: str = os.getenv("APP_ENV", "development").strip().lower()
    app_version: str = "0.1.0-mvp-skeleton"
    default_timezone: str = os.getenv("DEFAULT_TIMEZONE", "Asia/Tashkent")
    public_app_url: str = os.getenv("PUBLIC_APP_URL", "http://localhost:5173").strip().rstrip("/")
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql://hemis_user:hemis_pass@localhost:5432/hemis_yordamchi",
    )
    private_upload_dir: str = os.getenv("PRIVATE_UPLOAD_DIR", "storage/private_uploads")
    max_upload_size_mb: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "10"))
    max_pdf_pages: int = int(os.getenv("MAX_PDF_PAGES", "50"))
    max_extracted_chars: int = int(os.getenv("MAX_EXTRACTED_CHARS", "100000"))
    max_docx_archive_entries: int = int(os.getenv("MAX_DOCX_ARCHIVE_ENTRIES", "200"))
    max_docx_uncompressed_mb: int = int(os.getenv("MAX_DOCX_UNCOMPRESSED_MB", "20"))
    text_preview_chars: int = int(os.getenv("TEXT_PREVIEW_CHARS", "400"))

    ai_provider: str = os.getenv("AI_PROVIDER", "mock").strip().lower()
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    hemis_token_secret: str = os.getenv("HEMIS_TOKEN_SECRET", "").strip()
    admin_emails: tuple[str, ...] = tuple(
        e.strip().lower()
        for e in os.getenv("ADMIN_EMAILS", "").split(",")
        if e.strip()
    )
    payment_card_number: str = os.getenv("PAYMENT_CARD_NUMBER", "8600 0000 0000 0000").strip()
    payment_card_holder: str = os.getenv("PAYMENT_CARD_HOLDER", "KARTA EGASI").strip()
    payment_note: str = os.getenv(
        "PAYMENT_NOTE",
        "Click / Payme / bank ilovasi orqali o‘tkazing va kartangizning oxirgi 4 raqamini kiriting",
    ).strip()
    gemini_model: str = os.getenv("GEMINI_MODEL", "").strip()
    ai_thinking_level: str = os.getenv("AI_THINKING_LEVEL", "LOW").strip().upper()
    max_ai_context_chars: int = int(os.getenv("MAX_AI_CONTEXT_CHARS", "24000"))
    ai_timeout_seconds: float = float(os.getenv("AI_TIMEOUT_SECONDS", "30"))
    ai_max_output_tokens: int = int(os.getenv("AI_MAX_OUTPUT_TOKENS", "1500"))
    ai_max_retries: int = int(os.getenv("AI_MAX_RETRIES", "2"))
    ai_max_runs_per_assignment: int = int(os.getenv("AI_MAX_RUNS_PER_ASSIGNMENT", "10"))
    ai_max_cost_per_assignment_usd: float = float(
        os.getenv("AI_MAX_COST_PER_ASSIGNMENT_USD", "0.25")
    )
    ai_daily_cost_limit_usd: float = float(
        os.getenv("AI_DAILY_COST_LIMIT_USD", "1.00")
    )
    ai_monthly_cost_limit_usd: float = float(
        os.getenv("AI_MONTHLY_COST_LIMIT_USD", "10.00")
    )
    ai_fallback_cost_usd: float = float(
        os.getenv("AI_FALLBACK_COST_USD", "0.05")
    )

    session_cookie_name: str = os.getenv("SESSION_COOKIE_NAME", "hemis_session").strip()
    csrf_cookie_name: str = os.getenv("CSRF_COOKIE_NAME", "hemis_csrf").strip()
    session_ttl_hours: int = int(os.getenv("SESSION_TTL_HOURS", "168"))
    session_cookie_secure: bool = _resolve_cookie_secure()
    session_cookie_samesite: str = os.getenv("SESSION_COOKIE_SAMESITE", "lax").strip().lower()
    auth_rate_limit_max_attempts: int = int(os.getenv("AUTH_RATE_LIMIT_MAX_ATTEMPTS", "5"))
    auth_rate_limit_window_seconds: int = int(
        os.getenv("AUTH_RATE_LIMIT_WINDOW_SECONDS", "300")
    )
    auth_rate_limit_block_seconds: int = int(
        os.getenv("AUTH_RATE_LIMIT_BLOCK_SECONDS", "600")
    )
    trust_proxy_headers: bool = (
        os.getenv("TRUST_PROXY_HEADERS", "false").strip().lower() in ("true", "1", "yes")
    )
    trusted_proxy_ips: tuple[str, ...] = tuple(
        ip.strip()
        for ip in os.getenv("TRUSTED_PROXY_IPS", "").split(",")
        if ip.strip()
    )

    email_provider: str = os.getenv("EMAIL_PROVIDER", "mock").strip().lower()
    email_from: str = os.getenv("EMAIL_FROM", "noreply@hemis-yordamchi.local").strip()
    smtp_host: str = os.getenv("SMTP_HOST", "localhost").strip()
    smtp_port: int = int(os.getenv("SMTP_PORT", "1025"))
    smtp_user: str = os.getenv("SMTP_USER", "").strip()
    smtp_password: str = os.getenv("SMTP_PASSWORD", "")
    smtp_use_tls: bool = (
        os.getenv("SMTP_USE_TLS", "false").strip().lower() in ("true", "1", "yes")
    )
    smtp_use_ssl: bool = (
        os.getenv("SMTP_USE_SSL", "false").strip().lower() in ("true", "1", "yes")
    )
    file_cleanup_interval_seconds: int = int(
        os.getenv("FILE_CLEANUP_INTERVAL_SECONDS", "60")
    )
    email_verify_ttl_hours: int = int(os.getenv("EMAIL_VERIFY_TTL_HOURS", "24"))
    password_reset_ttl_minutes: int = int(os.getenv("PASSWORD_RESET_TTL_MINUTES", "30"))

    cors_origins: tuple[str, ...] = tuple(
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000",
        ).split(",")
        if origin.strip()
    )

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def max_docx_uncompressed_bytes(self) -> int:
        return self.max_docx_uncompressed_mb * 1024 * 1024


def validate_production_config(cfg: Settings | None = None) -> None:
    target = cfg or settings
    if target.ai_provider not in ("mock", "gemini"):
        raise RuntimeError(f"Noma’lum AI_PROVIDER qiymati: {target.ai_provider}")
    if target.ai_thinking_level not in ALLOWED_THINKING_LEVELS:
        raise RuntimeError(
            f"Noto‘g‘ri AI_THINKING_LEVEL qiymati: {target.ai_thinking_level}"
        )
    if target.ai_max_retries < 0 or target.ai_max_retries > 3:
        raise RuntimeError("AI_MAX_RETRIES 0..3 oralig‘ida bo‘lishi shart")
    if target.email_provider not in ("mock", "smtp"):
        raise RuntimeError(
            f"Noma’lum EMAIL_PROVIDER qiymati: {target.email_provider}"
        )
    if target.email_provider == "smtp" and target.smtp_use_tls and target.smtp_use_ssl:
        raise RuntimeError(
            "SMTP_USE_TLS va SMTP_USE_SSL bir vaqtda yoqilishi mumkin emas"
        )
    if target.app_env == "production":
        if target.ai_provider == "mock":
            raise RuntimeError(
                "Production muhitida AI_PROVIDER=mock ishlatilishi mumkin emas"
            )
        if target.ai_daily_cost_limit_usd <= 0 or target.ai_monthly_cost_limit_usd <= 0:
            raise RuntimeError(
                "Production muhitida AI_DAILY_COST_LIMIT_USD va AI_MONTHLY_COST_LIMIT_USD > 0 bo‘lishi shart"
            )
        if target.ai_daily_cost_limit_usd > target.ai_monthly_cost_limit_usd:
            raise RuntimeError(
                "AI_DAILY_COST_LIMIT_USD oylik limitdan katta bo‘lishi mumkin emas"
            )
        if target.ai_provider == "gemini":
            if not target.gemini_api_key.strip():
                raise RuntimeError(
                    "Production muhitida AI_PROVIDER=gemini uchun GEMINI_API_KEY ko‘rsatilishi shart"
                )
            if not target.gemini_model.strip():
                raise RuntimeError(
                    "Production muhitida AI_PROVIDER=gemini uchun GEMINI_MODEL ko‘rsatilishi shart"
                )
            if get_model_pricing(target.gemini_model) is None:
                raise RuntimeError(
                    f"Production muhitida narxi noma’lum GEMINI_MODEL rad etildi: {target.gemini_model}"
                )
            worst_case = compute_worst_case_cost_usd(
                target.gemini_model,
                target.max_ai_context_chars,
                target.ai_max_output_tokens,
            )
            if target.ai_fallback_cost_usd < worst_case:
                raise RuntimeError(
                    f"AI_FALLBACK_COST_USD ({target.ai_fallback_cost_usd}) worst-case xarajatdan ({worst_case}) kam bo‘lishi mumkin emas"
                )
        if target.email_provider == "mock":
            raise RuntimeError(
                "Production muhitida EMAIL_PROVIDER=mock ishlatilishi mumkin emas"
            )
        if not target.public_app_url or not target.public_app_url.startswith("https://"):
            raise RuntimeError(
                "Production muhitida PUBLIC_APP_URL https:// bilan boshlanishi shart"
            )
        if target.email_provider == "smtp":
            host = target.smtp_host.strip().lower()
            if not host or host in ("localhost", "127.0.0.1", "::1"):
                raise RuntimeError(
                    "Production muhitida haqiqiy SMTP_HOST ko‘rsatilishi shart"
                )
            if not (1 <= target.smtp_port <= 65535):
                raise RuntimeError("Production muhitida SMTP_PORT 1..65535 oralig‘ida bo‘lishi shart")
            if not target.email_from or "@" not in target.email_from:
                raise RuntimeError("Production muhitida yaroqli EMAIL_FROM ko‘rsatilishi shart")
            if not (target.smtp_use_tls or target.smtp_use_ssl):
                raise RuntimeError(
                    "Production muhitida shifrlangan SMTP transporti (SMTP_USE_TLS yoki SMTP_USE_SSL) majburiy"
                )


settings = Settings()
