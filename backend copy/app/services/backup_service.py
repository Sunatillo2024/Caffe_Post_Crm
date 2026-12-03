"""Backup service (BUSINESS_RULES §9, B1–B5).

- VACUUM INTO produces a consistent, WAL-safe snapshot
- manifest carries schema version + checksum + row counts
- retention prunes oldest beyond the configured limit
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.core.errors import NotFoundError, ValidationError
from app.core.time import now_local
from app.schemas.schemas import BackupInfo

MANIFEST_SUFFIX = ".json"


def backup_name(stamp: str) -> str:
    return f"cafepos-{stamp}.db"


def create_backup(session: Session, kind: str = "manual") -> BackupInfo:
    """B2: snapshot DB + manifest. Returns info; raises on failure."""
    settings.ensure_dirs()
    stamp = now_local().strftime("%Y%m%d-%H%M%S")
    name = backup_name(stamp)
    target = settings.backup_dir / name
    src = sqlite3.connect(str(settings.db_path))
    dst = sqlite3.connect(str(target))
    with dst:
        src.backup(dst)
    src.close()
    dst.close()

    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    schema_version = session.scalar(text("SELECT version_num FROM alembic_version"))
    row_counts = {
        table: session.scalar(text(f"SELECT COUNT(*) FROM {table}"))
        for table in ("orders", "payments", "stock_movements", "cash_movements", "expenses")
    }
    manifest = {
        "created_at": now_local().isoformat(),
        "schema_version": schema_version,
        "sha256": digest,
        "row_counts": row_counts,
        "kind": kind,
    }
    (settings.backup_dir / f"{name}{MANIFEST_SUFFIX}").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False)
    )
    prune_backups()
    return BackupInfo(
        name=name,
        created_at=manifest["created_at"],
        size_bytes=target.stat().st_size,
        sha256=digest,
        schema_version=schema_version,
        kind=kind,
    )


def list_backups() -> list[BackupInfo]:
    settings.ensure_dirs()
    out: list[BackupInfo] = []
    for manifest_path in sorted(settings.backup_dir.glob(f"*.db{MANIFEST_SUFFIX}"), reverse=True):
        db_path = manifest_path.with_suffix("")  # strip .json
        if not db_path.exists():
            continue
        try:
            data = json.loads(manifest_path.read_text())
        except json.JSONDecodeError:
            continue
        out.append(
            BackupInfo(
                name=db_path.name,
                created_at=data.get("created_at", ""),
                size_bytes=db_path.stat().st_size,
                sha256=data.get("sha256", ""),
                schema_version=data.get("schema_version"),
                kind=data.get("kind"),
            )
        )
    return out


def verify_backup(name: str) -> BackupInfo:
    """B4-1: checksum + schema-version validation before any restore."""
    info = next((b for b in list_backups() if b.name == name), None)
    if info is None:
        raise NotFoundError("Резервная копия")
    path = settings.backup_dir / name
    if hashlib.sha256(path.read_bytes()).hexdigest() != info.sha256:
        raise ValidationError("Файл резервной копии повреждён (контрольная сумма не совпадает)")
    if not info.schema_version:
        raise ValidationError("В манифесте резервной копии нет версии схемы")
    return info


def prune_backups() -> None:
    """B3: delete `manual`/`scheduled` snapshots older than retention_days.

    Pre-migration and pre-restore copies are safety artifacts (B1/B4) and are
    never pruned automatically.
    """
    from datetime import datetime, timedelta

    from app.services.settings_service import get_section  # local import avoids cycle

    session = None
    retention_days = 14
    try:
        from app.db.session import SessionLocal

        session = SessionLocal()
        # Backups are a platform-level artifact (admin only); use the first
        # cafe's retention setting when no tenant is bound, else the default.
        cafe = session.execute(
            text("SELECT id FROM cafes ORDER BY id LIMIT 1")
        ).scalar()
        if cafe is not None:
            retention_days = int(
                get_section(session, "backup", int(cafe)).get("retention_days", 14)
            )
    finally:
        if session is not None:
            session.close()

    cutoff = now_local() - timedelta(days=max(1, retention_days))
    for manifest_path in settings.backup_dir.glob(f"*.db{MANIFEST_SUFFIX}"):
        try:
            data = json.loads(manifest_path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if data.get("kind") not in {"manual", "scheduled"}:
            continue
        db_path = manifest_path.with_suffix("")
        try:
            created = datetime.fromisoformat(data.get("created_at", ""))
        except (TypeError, ValueError):
            created = None
        if created is None:
            # Fall back to file time when the manifest is incomplete.
            created = datetime.fromtimestamp(db_path.stat().st_mtime, tz=cutoff.tzinfo)
        if created.tzinfo is None:
            created = created.replace(tzinfo=cutoff.tzinfo)
        if created < cutoff:
            db_path.unlink(missing_ok=True)
            manifest_path.unlink(missing_ok=True)


def restore_backup(name: str) -> str:
    """B4: validate → move live DB aside → copy backup in → caller restarts sidecar.

    Returns the path of the pre-restore copy (for rollback/audit).
    """
    verify_backup(name)
    stamp = now_local().strftime("%Y%m%d-%H%M%S")
    pre_restore = Path(settings.data_dir) / f"cafepos.pre-restore-{stamp}.db"
    live = Path(settings.db_path)
    if live.exists():
        live.rename(pre_restore)
    # The old WAL/SHM belong to the moved file; never let them attach to the
    # freshly restored database.
    for suffix in ("-wal", "-shm"):
        stale = Path(str(live) + suffix)
        if stale.exists():
            stale.rename(Path(str(pre_restore) + suffix))

    src = sqlite3.connect(str(settings.backup_dir / name))
    dst = sqlite3.connect(str(live))
    with dst:
        src.backup(dst)
    src.close()
    dst.close()

    # Verify the restored database logically (byte equality is not guaranteed
    # across SQLite backup API copies).
    check = sqlite3.connect(str(live))
    try:
        integrity = check.execute("PRAGMA integrity_check").fetchone()[0]
        has_alembic = check.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='alembic_version'"
        ).fetchone()[0]
    finally:
        check.close()
    if integrity != "ok" or not has_alembic:
        live.unlink(missing_ok=True)
        if pre_restore.exists():
            pre_restore.rename(live)
        raise ValidationError("Восстановленный файл не прошёл проверку — изменения откатаны")
    return str(pre_restore)
