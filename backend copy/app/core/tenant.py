"""Per-request tenant binding for cafe-scoped queries.

The authenticated cafe owner's `cafe_id` is attached to the SQLAlchemy session
(`session.info`) by the `require_cafe_owner` dependency. Unlike a ContextVar,
the session object is shared between the dependency and the endpoint even when
FastAPI runs them in different threadpool workers, so every service call in the
same request sees the same tenant.

Services must use `scoped()` / `get_scoped()` instead of unscoped queries for
business tables: the frontend never supplies the cafe id, and a row that
belongs to another cafe is reported as not found.
"""

from __future__ import annotations

from typing import TypeVar

from sqlalchemy import Select
from sqlalchemy.orm import Session

from app.core.errors import DomainError, NotFoundError

CAFE_KEY = "cafepos.cafe_id"

T = TypeVar("T")


def bind_cafe(session: Session, cafe_id: int) -> None:
    session.info[CAFE_KEY] = int(cafe_id)


def bound_cafe_id(session: Session) -> int | None:
    value = session.info.get(CAFE_KEY)
    return int(value) if value is not None else None


def cafe_id(session: Session) -> int:
    value = bound_cafe_id(session)
    if value is None:
        raise DomainError(
            "NO_CAFE",
            "К этой учётной записи не привязано кафе",
            status=403,
        )
    return value


def scoped(session: Session, stmt: Select, model: type) -> Select:
    """Restrict a SELECT to the authenticated cafe."""
    return stmt.where(model.cafe_id == cafe_id(session))


def get_scoped(session: Session, model: type[T], ident: int, entity: str) -> T:
    """Load a row only if it belongs to the authenticated cafe.

    A cross-cafe id is indistinguishable from a missing id (404), so the API
    never leaks the existence of another cafe's records.
    """
    row = session.get(model, ident)
    if row is None or getattr(row, "cafe_id", None) != cafe_id(session):
        raise NotFoundError(entity)
    return row


def get_scoped_or_none(session: Session, model: type[T], ident: int | None) -> T | None:
    if ident is None:
        return None
    row = session.get(model, ident)
    if row is None or getattr(row, "cafe_id", None) != cafe_id(session):
        return None
    return row
