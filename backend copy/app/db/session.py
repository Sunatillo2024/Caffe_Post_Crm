"""Engine & session factory — SQLite in WAL mode with FK enforcement.

Safety rules (ARCHITECTURE.md §6, BUSINESS_RULES §8):
- WAL + synchronous=NORMAL: crash-safe, fast on the old target SSD
- foreign_keys=ON on every connection
- busy_timeout 5 s
"""

from __future__ import annotations

from collections.abc import Generator

from fastapi import Request
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings


def _set_pragmas(dbapi_conn, _record) -> None:
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


def make_engine(path: str | None = None) -> Engine:
    url = f"sqlite:///{path or settings.db_path}"
    engine = create_engine(url, connect_args={"check_same_thread": False})
    event.listen(engine, "connect", _set_pragmas)
    return engine


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session(request: Request) -> Generator[Session, None, None]:
    """FastAPI dependency: one transaction per request.

    Services only `flush()`; the request transaction is committed by the
    `commit_before_send` middleware *before* the response reaches the client,
    so a follow-up request can never miss a row that the previous response
    claimed to have written. The teardown commit is a safety net for direct
    calls that bypass the middleware; it rolls back the whole request on error
    (API_CONTRACT §3 atomicity).
    """
    session = SessionLocal()
    # The middleware commits this exact object at the response boundary. The
    # state entry is also what makes a commit failure abort the response.
    request.state.db_session = session
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
