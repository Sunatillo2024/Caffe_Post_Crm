"""Settings endpoints (API_CONTRACT §2.11). Secrets are write-only."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_cafe_owner, require_token
from app.core.errors import NotFoundError, ValidationError
from app.db.session import get_session
from app.models.auth import User
from app.schemas.schemas import SettingsPut
from app.services import audit_service, settings_service

router = APIRouter(
    prefix="/settings",
    tags=["settings"],
    dependencies=[Depends(require_token), Depends(require_cafe_owner)],
)


def _check_section(section: str) -> None:
    if section not in settings_service.PUBLIC_SECTIONS:
        raise NotFoundError("Раздел настроек", f"Неизвестный раздел: {section}")


@router.get("/{section}")
def get_section(section: str, session: Session = Depends(get_session)) -> dict[str, Any]:
    _check_section(section)
    return settings_service.get_public_section(session, section)


@router.put("/{section}")
def put_section(
    section: str,
    data: SettingsPut,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> dict[str, Any]:
    _check_section(section)
    # A raw PIN is write-only: it is hashed in the service and never audited.
    audit_payload = {k: v for k, v in data.values.items() if k != "pin"}
    try:
        updated = settings_service.set_section(session, section, data.values)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    audit_service.record(
        session,
        f"settings.{section}.changed",
        entity_type="settings",
        entity_id=section,
        payload=audit_payload,
        actor=user.username,
    )
    session.flush()
    return updated
