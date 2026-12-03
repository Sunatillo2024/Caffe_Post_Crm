"""Scheduled backup due-check and retention safety."""

from __future__ import annotations

from datetime import datetime, timedelta

from app.config import settings
from app.db.session import SessionLocal
from app.services import backup_scheduler, backup_service, settings_service


def test_due_backup_runs_once_per_interval(client):
    with SessionLocal() as session:
        first = backup_scheduler.due_backup(session)
        assert first is not None
        assert first.kind == "scheduled"
        # A second check inside the interval must not create another snapshot.
        assert backup_scheduler.due_backup(session) is None

        # Rewind the clock past the interval: due again.
        later = datetime.now() + timedelta(hours=48)
        assert backup_scheduler.due_backup(session, now=later) is not None


def test_prune_keeps_pre_migration_copies(client):
    settings.ensure_dirs()
    pre = settings.backup_dir / "cafepos-20000101-000000-pre-migration.db"
    pre.write_bytes(b"legacy")
    (settings.backup_dir / f"{pre.name}.json").write_text(
        '{"kind": "pre-migration", "created_at": "2000-01-01T00:00:00+06:00"}'
    )

    with SessionLocal() as session:
        settings_service.set_section(
            session, "backup", {"retention_days": 1}, cafe_id=1
        )

    backup_service.prune_backups()
    assert pre.exists(), "pre-migration safety copies must never be pruned"
