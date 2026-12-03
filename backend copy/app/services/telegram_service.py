"""Telegram outbox (DATABASE_SCHEMA §2.8).

Messages are queued transactionally; actual delivery is the network worker's
job. Nothing here fabricates delivery: a row stays `pending` until a real bot
worker sends it and records an attempt.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import tenant
from app.core.time import iso, now_local
from app.models.system import AppSetting
from app.models.telegram import OUTBOX_PENDING, TelegramDeliveryLog, TelegramOutbox
from app.schemas.schemas import TelegramSettingsIn, TelegramSettingsOut
from app.services import settings_service

SECTION = "telegram"


def settings_out(session: Session) -> TelegramSettingsOut:
    values = settings_service.get_section(session, SECTION)
    return TelegramSettingsOut(
        owner_chat_id=str(values.get("owner_chat_id") or ""),
        report_time=str(values.get("report_time") or "21:00"),
        enabled=bool(values.get("enabled")),
        token_set=bool(values.get("bot_token_enc")),
    )


def update_settings(session: Session, data: TelegramSettingsIn) -> TelegramSettingsOut:
    payload: dict[str, Any] = {}
    if data.bot_token is not None:
        payload["bot_token_enc"] = data.bot_token.strip()
    if data.owner_chat_id is not None:
        payload["owner_chat_id"] = data.owner_chat_id.strip()
    if data.report_time is not None:
        payload["report_time"] = data.report_time
    if data.enabled is not None:
        payload["enabled"] = data.enabled

    cafe_id = tenant.cafe_id(session)
    merged = {**settings_service.get_section(session, SECTION), **payload}
    row = session.get(AppSetting, (cafe_id, SECTION))
    if row is None:
        session.add(
            AppSetting(
                cafe_id=cafe_id,
                key=SECTION,
                value_json=json.dumps(merged, ensure_ascii=False),
            )
        )
    else:
        row.value_json = json.dumps(merged, ensure_ascii=False)
    session.flush()
    return settings_out(session)


def enqueue(session: Session, channel: str, payload: dict[str, Any]) -> TelegramOutbox:
    row = TelegramOutbox(
        cafe_id=tenant.cafe_id(session),
        uuid=str(uuid.uuid4()),
        channel=channel,
        payload_json=json.dumps(payload, ensure_ascii=False),
        status=OUTBOX_PENDING,
        attempts=0,
        created_at=iso(now_local()),
    )
    session.add(row)
    session.flush()
    return row


def list_outbox(session: Session, *, limit: int = 50) -> list[TelegramOutbox]:
    return list(
        session.scalars(
            tenant.scoped(
                session,
                select(TelegramOutbox).order_by(TelegramOutbox.id.desc()),
                TelegramOutbox,
            ).limit(limit)
        )
    )


def list_logs(session: Session, *, limit: int = 50) -> list[TelegramDeliveryLog]:
    return list(
        session.scalars(
            select(TelegramDeliveryLog)
            .join(TelegramOutbox, TelegramDeliveryLog.outbox_id == TelegramOutbox.id)
            .where(TelegramOutbox.cafe_id == tenant.cafe_id(session))
            .order_by(TelegramDeliveryLog.id.desc())
            .limit(limit)
        )
    )
