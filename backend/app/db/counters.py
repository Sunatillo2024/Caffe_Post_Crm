"""Transactional sequence counters (DATABASE_SCHEMA §2.7) — receipt numbering."""

from __future__ import annotations

from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.tenant import cafe_id as tenant_cafe_id
from app.models.system import Counter


def next_value(session: Session, name: str, cafe_id: int | None = None) -> int:
    """Atomically increment and return the counter value for `name`.

    A read-then-insert raced under concurrent requests. The upsert below is a
    single atomic statement on SQLite and PostgreSQL, so the counter is safe
    inside the caller's transaction: if the transaction rolls back, the
    increment rolls back with it (V-06).
    """
    owner_cafe = cafe_id if cafe_id is not None else tenant_cafe_id(session)
    dialect = session.get_bind().dialect.name
    if dialect == "sqlite":
        statement = (
            sqlite_insert(Counter)
            .values(cafe_id=owner_cafe, name=name, value=1)
            .on_conflict_do_update(
                index_elements=["cafe_id", "name"],
                set_={"value": Counter.value + 1},
            )
            .returning(Counter.value)
        )
        value = session.execute(statement).scalar_one()
        return int(value)
    if dialect == "postgresql":
        statement = (
            postgres_insert(Counter)
            .values(cafe_id=owner_cafe, name=name, value=1)
            .on_conflict_do_update(
                index_elements=["cafe_id", "name"],
                set_={"value": Counter.value + 1},
            )
            .returning(Counter.value)
        )
        value = session.execute(statement).scalar_one()
        return int(value)

    # Generic fallback: lock the row for the duration of the transaction.
    row = session.get(Counter, (owner_cafe, name), with_for_update=True)
    if row is None:
        row = Counter(cafe_id=owner_cafe, name=name, value=1)
        session.add(row)
        session.flush()
        return 1
    row.value += 1
    session.flush()
    return int(row.value)
