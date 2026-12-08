"""SQLAlchemy engine and session management (PostgreSQL or SQLite)."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings, PROJECT_ROOT

_settings = AppSettings.from_env()

# Ensure local data directory exists when using SQLite fallback
if _settings.database_url.startswith("sqlite"):
    (PROJECT_ROOT / "data").mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        _settings.database_url,
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
        future=True,
    )
else:
    engine = create_engine(
        _settings.database_url,
        pool_size=10,
        max_overflow=20,
        pool_recycle=1800,
        pool_pre_ping=True,
        future=True,
    )

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
