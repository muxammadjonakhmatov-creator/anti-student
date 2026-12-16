from abc import ABC, abstractmethod
from dataclasses import dataclass
from email.message import EmailMessage as StdEmailMessage
import smtplib

from app.core.config import settings


@dataclass(frozen=True)
class EmailPayload:
    to_email: str
    subject: str
    text_body: str


class EmailProvider(ABC):
    @abstractmethod
    def send_email(self, message: EmailPayload) -> None:
        raise NotImplementedError


class MockEmailProvider(EmailProvider):
    """
    Lokal testlar uchun xotira ichidagi e-mail provayder.
    Ochiq tokenlar va havolalarni loglarga yozmaydi.
    """

    def __init__(self) -> None:
        self.sent_messages: list[EmailPayload] = []

    def send_email(self, message: EmailPayload) -> None:
        self.sent_messages.append(message)


class SmtpEmailProvider(EmailProvider):
    """Lokal mail-catcher (Mailpit/MailHog) yoki keyingi SMTP server uchun provayder."""

    def send_email(self, message: EmailPayload) -> None:
        msg = StdEmailMessage()
        msg["From"] = settings.email_from
        msg["To"] = message.to_email
        msg["Subject"] = message.subject
        msg.set_content(message.text_body)

        if settings.smtp_use_ssl:
            with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=10) as client:
                if settings.smtp_user:
                    client.login(settings.smtp_user, settings.smtp_password)
                client.send_message(msg)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as client:
                if settings.smtp_use_tls:
                    client.starttls()
                if settings.smtp_user:
                    client.login(settings.smtp_user, settings.smtp_password)
                client.send_message(msg)


_mock_provider = MockEmailProvider()


def get_email_provider() -> EmailProvider:
    if settings.email_provider == "mock":
        if settings.app_env == "production":
            raise RuntimeError("Production muhitida MockEmailProvider taqiqlangan")
        return _mock_provider
    if settings.email_provider == "smtp":
        return SmtpEmailProvider()
    raise ValueError(f"Qo‘llab-quvvatlanmaydigan EMAIL_PROVIDER: {settings.email_provider}")


def build_action_fragment_link(param_name: str, raw_token: str) -> str:
    """
    Havolani faqat PUBLIC_APP_URL dan tuzadi (Host/X-Forwarded-Host ishlatilmaydi)
    va tokenni query parametrida emas, URL fragmentida (#) uzatadi.
    """
    base = settings.public_app_url.rstrip("/")
    return f"{base}/#{param_name}={raw_token}"
