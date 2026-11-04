"""Koneksi database: engine, session, dan dependency FastAPI."""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings
from app.core.config import normalisasi_database_url


class Base(DeclarativeBase):
    pass


def _build_engine():
    settings = get_settings()
    kwargs = {"pool_pre_ping": True}
    url = normalisasi_database_url(settings.database_url)
    if url.startswith("sqlite"):
        kwargs = {"connect_args": {"check_same_thread": False}}
    return create_engine(url, **kwargs)


engine = _build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
