"""Backup endpoints (API_CONTRACT §2.11, BUSINESS_RULES §9)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import require_admin, require_token
from app.core.errors import ConflictError
from app.db import session as db_session
from app.db.session import get_session
from app.models.auth import User
from app.schemas.schemas import BackupInfo, RestoreIn
from app.services import audit_service, backup_service

router = APIRouter(
    prefix="/backups",
    tags=["backups"],
    dependencies=[Depends(require_token), Depends(require_admin)],
)


@router.get("", response_model=list[BackupInfo])
def list_backups() -> list[BackupInfo]:
    return backup_service.list_backups()


@router.post("", response_model=BackupInfo, status_code=201)
def create_backup(
    session: Session = Depends(get_session),
    user: User = Depends(require_admin),
) -> BackupInfo:
    info = backup_service.create_backup(session, kind="manual")
    audit_service.record(
        session,
        "backup.created",
        entity_type="backup",
        entity_id=info.name,
        payload={"sha256": info.sha256, "size_bytes": info.size_bytes},
        actor=user.username,
    )
    session.flush()
    return info


@router.post("/{name}/restore")
def restore_backup(
    name: str,
    _data: RestoreIn | None = None,
    user: User = Depends(require_admin),
) -> dict[str, bool]:
    """B4: refuse while a shift is open; validate, swap the DB, then audit.

    Uses short-lived sessions only — the live file is replaced, so the pooled
    connections must be disposed before and reused after the swap.
    """
    check = db_session.SessionLocal()
    try:
        open_shifts = check.execute(
            text("SELECT COUNT(*) FROM cash_shifts WHERE status = 'open'")
        ).scalar_one()
        if int(open_shifts or 0) > 0:
            raise ConflictError(
                "SHIFT_OPEN",
                "Нельзя восстанавливать при открытой смене — сначала закройте смену",
            )
        backup_service.verify_backup(name)
    finally:
        check.close()

    db_session.engine.dispose()
    try:
        pre_restore = backup_service.restore_backup(name)
    except Exception:
        db_session.engine.dispose()
        raise
    db_session.engine.dispose()

    audit = db_session.SessionLocal()
    try:
        audit_service.record(
            audit,
            "backup.restored",
            entity_type="backup",
            entity_id=name,
            payload={"pre_restore_copy": pre_restore},
            actor=user.username,
        )
        audit.commit()
    finally:
        audit.close()
    return {"ok": True}
