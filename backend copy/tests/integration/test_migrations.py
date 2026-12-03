"""Migration & database foundation checks (Phase 3 acceptance)."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import text

from app.config import settings
from app.db import session as db_session
from app.db.migrations import run_migrations


def test_migrations_are_idempotent_and_seeded_once(pos_client):
    before = pos_client.get("/api/v1/bootstrap").json()
    run_migrations()  # no-op when already at head
    after = pos_client.get("/api/v1/bootstrap").json()
    assert len(before["tables"]) == len(after["tables"]) == 10
    assert len(before["categories"]) == len(after["categories"]) == 5


def test_schema_contains_expected_tables(client):
    db_session.engine.dispose()
    assert Path(settings.db_path).exists()
    session = db_session.SessionLocal()
    try:
        names = {
            row[0]
            for row in session.execute(
                text("SELECT name FROM sqlite_master WHERE type='table'")
            )
        }
        version = session.scalar(text("SELECT version_num FROM alembic_version"))
    finally:
        session.close()
    assert version
    for table in (
        "products",
        "orders",
        "order_items",
        "payments",
        "refunds",
        "cash_shifts",
        "cash_movements",
        "stock_levels",
        "stock_movements",
        "expenses",
        "telegram_outbox",
        "audit_log",
        "app_settings",
        "counters",
    ):
        assert table in names


def test_sqlite_pragmas(client):
    session = db_session.SessionLocal()
    try:
        assert session.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert session.execute(text("PRAGMA foreign_keys")).scalar() == 1
    finally:
        session.close()
