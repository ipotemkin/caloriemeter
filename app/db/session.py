"""SQLAlchemy engine and session factory."""

from collections.abc import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def _create_engine():
    settings = get_settings()
    url = settings.database_url
    connect_args = {}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(url, connect_args=connect_args)


engine = _create_engine()
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session for FastAPI deps."""

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_sqlite_user_comments() -> None:
    """Add user_comments to analyses on existing SQLite DBs."""

    url = get_settings().database_url
    if not url.startswith("sqlite"):
        return
    insp = inspect(engine)
    if "analyses" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("analyses")}
    if "user_comments" in cols:
        return
    with engine.begin() as conn:
        conn.execute(
            text("ALTER TABLE analyses ADD COLUMN user_comments TEXT DEFAULT ''")
        )


def init_db() -> None:
    """Create tables if missing."""

    from app.db import models  # noqa: PLC0415

    models.Base.metadata.create_all(bind=engine)
    _ensure_sqlite_user_comments()
