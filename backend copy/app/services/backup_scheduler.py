"""Scheduled automatic backups (master prompt §7, BUSINESS_RULES B1–B3).

A daemon thread checks every minute whether the configured interval has
elapsed. The check itself is a pure function (`due_backup`) so tests never need
to wait on a timer. Backups are local SQLite snapshots made with the backup API
and are pruned by age (only `manual`/`scheduled` files; pre-migration and
pre-restore safety copies are never deleted).
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.schemas.schemas import BackupInfo
from app.services import backup_service, settings_service

log = logging.getLogger("cafepos.backup")

_CHECK_INTERVAL_SECONDS = 60
_STARTUP_DELAY_SECONDS = 30


def _latest_backup_age(now: datetime) -> timedelta | None:
    latest: datetime | None = None
    for info in backup_service.list_backups():
        try:
            created = datetime.fromisoformat(info.created_at)
        except (TypeError, ValueError):
            continue
        if latest is None or created > latest:
            latest = created
    if latest is None:
        return None
    # `now_local()` carries the local offset; compare naive values safely.
    if latest.tzinfo is not None:
        latest = latest.replace(tzinfo=None)
    return now.replace(tzinfo=None) - latest


def due_backup(session: Session, now: datetime | None = None) -> BackupInfo | None:
    """Create a scheduled backup when the interval has elapsed."""
    moment = now or datetime.now()
    # Backups are a platform artifact, not tenant data: use the first cafe's
    # schedule (the app is designed around one installed cafe per data dir).
    cafe = session.execute(text("SELECT id FROM cafes ORDER BY id LIMIT 1")).scalar()
    try:
        interval_hours = float(
            settings_service.get_section(session, "backup", int(cafe) if cafe else None).get(
                "interval_hours", 4
            )
        )
    except (TypeError, ValueError, Exception):  # noqa: BLE001 - fall back to default
        interval_hours = 4.0
    if interval_hours <= 0:
        return None
    age = _latest_backup_age(moment)
    if age is not None and age < timedelta(hours=interval_hours):
        return None
    return backup_service.create_backup(session, kind="scheduled")


class BackupScheduler:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="cafepos-backups", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    def _run(self) -> None:
        # Give startup (migrations, first requests) a quiet window first.
        if self._stop.wait(_STARTUP_DELAY_SECONDS):
            return
        while not self._stop.is_set():
            try:
                with SessionLocal() as session:
                    info = due_backup(session)
                if info is not None:
                    log.info("scheduled backup created: %s", info.name)
            except Exception:  # a failed backup must not kill the app
                log.exception("scheduled backup failed")
            if self._stop.wait(_CHECK_INTERVAL_SECONDS):
                return


scheduler = BackupScheduler()
