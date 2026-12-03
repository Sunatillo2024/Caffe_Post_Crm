"""Telegram settings & outbox endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_cafe_owner, require_token
from app.core.time import today_business_date
from app.db.session import get_session
from app.models.auth import User
from app.schemas.schemas import (
    TelegramLogOut,
    TelegramOutboxOut,
    TelegramSettingsIn,
    TelegramSettingsOut,
)
from app.services import audit_service, report_service, telegram_service

router = APIRouter(
    prefix="/telegram",
    tags=["telegram"],
    dependencies=[Depends(require_token), Depends(require_cafe_owner)],
)


@router.get("/settings", response_model=TelegramSettingsOut)
def get_settings(session: Session = Depends(get_session)) -> TelegramSettingsOut:
    return telegram_service.settings_out(session)


@router.put("/settings", response_model=TelegramSettingsOut)
def put_settings(
    data: TelegramSettingsIn,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> TelegramSettingsOut:
    settings = telegram_service.update_settings(session, data)
    audit_service.record(
        session,
        "settings.telegram.changed",
        entity_type="settings",
        entity_id="telegram",
        payload={"enabled": settings.enabled, "report_time": settings.report_time},
        actor=user.username,
    )
    session.flush()
    return settings


@router.get("/outbox", response_model=list[TelegramOutboxOut])
def outbox(
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(get_session),
) -> list[TelegramOutboxOut]:
    return telegram_service.list_outbox(session, limit=limit)


@router.get("/logs", response_model=list[TelegramLogOut])
def logs(
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(get_session),
) -> list[TelegramLogOut]:
    return telegram_service.list_logs(session, limit=limit)


@router.post("/test", response_model=TelegramOutboxOut, status_code=201)
def queue_test(
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> TelegramOutboxOut:
    """Queue today's report for the configured chat (delivered by the bot worker)."""
    settings = telegram_service.settings_out(session)
    today = report_service.daily_totals(session, today_business_date())
    row = telegram_service.enqueue(
        session,
        "manual_report",
        {
            "chat_id": settings.owner_chat_id,
            "business_date": today.business_date.isoformat(),
            "net_sales_minor": today.net_sales_minor,
        },
    )
    audit_service.record(
        session,
        "telegram.test_queued",
        entity_type="telegram_outbox",
        entity_id=row.id,
        actor=user.username,
    )
    session.flush()
    return row
