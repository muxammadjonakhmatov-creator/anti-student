import sqlite3
from collections.abc import Generator
from typing import Any

from app.core.config import settings


def get_sqlalchemy_url(database_url: str | None = None) -> str:
    url = database_url or settings.database_url
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    return url


def check_database_connection(database_url: str | None = None) -> dict[str, Any]:
    """
    PostgreSQL yoki SQLite ulanishini xavfsiz tekshiradi.
    Maxfiy parollarni javobga chiqarmaydi.
    """
    url = database_url or settings.database_url

    if url.startswith("sqlite:///"):
        db_path = url.replace("sqlite:///", "", 1) or ":memory:"
        try:
            conn = sqlite3.connect(db_path, timeout=2.0)
            conn.execute("SELECT 1")
            conn.close()
            return {
                "engine": "sqlite",
                "connected": True,
                "detail": "SQLite ulanishi faol",
            }
        except Exception as exc:
            return {
                "engine": "sqlite",
                "connected": False,
                "detail": f"SQLite xatosi: {type(exc).__name__}",
            }

    if url.startswith("postgresql://") or url.startswith("postgres://"):
        try:
            import psycopg  # type: ignore
        except ImportError:
            return {
                "engine": "postgresql",
                "connected": False,
                "detail": "psycopg drayveri o‘rnatilmagan (pip install psycopg[binary])",
            }

        try:
            with psycopg.connect(url, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
            return {
                "engine": "postgresql",
                "connected": True,
                "detail": "PostgreSQL ulanishi faol",
            }
        except Exception as exc:
            return {
                "engine": "postgresql",
                "connected": False,
                "detail": f"PostgreSQL ulanib bo‘lmadi: {type(exc).__name__}",
            }

    return {
        "engine": "unknown",
        "connected": False,
        "detail": "Qo‘llab-quvvatlanmaydigan DATABASE_URL sxemasi",
    }


try:
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

    class Base(DeclarativeBase):
        pass

    _engine = None
    _SessionLocal = None

    def get_engine():
        global _engine
        if _engine is None:
            sa_url = get_sqlalchemy_url()
            connect_args = {"check_same_thread": False} if sa_url.startswith("sqlite") else {}
            _engine = create_engine(sa_url, pool_pre_ping=True, connect_args=connect_args)
        return _engine

    def get_session_factory():
        global _SessionLocal
        if _SessionLocal is None:
            _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=get_engine())
        return _SessionLocal

    def verify_sqlalchemy_ready() -> None:
        try:
            with get_engine().connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception as exc:
            raise RuntimeError(
                f"Ma’lumotlar bazasiga ulanib bo‘lmadi: {type(exc).__name__}"
            ) from exc

    def get_db() -> Generator[Session, None, None]:
        db = get_session_factory()()
        try:
            yield db
        finally:
            db.close()

except ImportError:
    Base = None  # type: ignore

    def verify_sqlalchemy_ready() -> None:
        raise RuntimeError("SQLAlchemy o‘rnatilmagan (pip install -r requirements.txt)")

    def get_session_factory():  # type: ignore
        raise RuntimeError("SQLAlchemy o‘rnatilmagan (pip install -r requirements.txt)")

    def get_db() -> Generator[Any, None, None]:  # type: ignore
        raise RuntimeError("SQLAlchemy o‘rnatilmagan (pip install -r requirements.txt)")
