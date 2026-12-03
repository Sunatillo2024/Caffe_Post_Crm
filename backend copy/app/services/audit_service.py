"""Audit trail (BUSINESS_RULES DP3).

Every mutating endpoint records an entry in `audit_log` inside the same
transaction as the change, so an audited action never exists without its trail.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import tenant
from app.core.time import iso, now_local
from app.models.system import AuditLog


def record(
    session: Session,
    action: str,
    *,
    entity_type: str | None = None,
    entity_id: str | int | None = None,
    payload: dict[str, Any] | None = None,
    actor: str = "cashier",
    cafe_id: int | None = None,
) -> AuditLog:
    """Append an audit entry to the current transaction."""
    entry = AuditLog(
        cafe_id=cafe_id if cafe_id is not None else tenant.bound_cafe_id(session),
        created_at=iso(now_local()),
        actor=actor,
        action=action,
        entity_type=entity_type,
        entity_id=None if entity_id is None else str(entity_id),
        payload_json=json.dumps(payload, ensure_ascii=False) if payload is not None else None,
    )
    session.add(entry)
    session.flush()
    return entry


def list_entries(
    session: Session,
    *,
    entity_type: str | None = None,
    action: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 50,
    offset: int = 0,
    cafe_id: int | None = None,
) -> tuple[list[AuditLog], int]:
    """Paginated audit query, newest first (cafe-scoped when bound)."""
    scope = cafe_id if cafe_id is not None else tenant.bound_cafe_id(session)
    conditions = []
    if scope is not None:
        conditions.append(AuditLog.cafe_id == scope)
    if entity_type:
        conditions.append(AuditLog.entity_type == entity_type)
    if action:
        conditions.append(AuditLog.action == action)
    if date_from:
        conditions.append(func.substr(AuditLog.created_at, 1, 10) >= date_from)
    if date_to:
        conditions.append(func.substr(AuditLog.created_at, 1, 10) <= date_to)

    total = int(session.scalar(select(func.count(AuditLog.id)).where(*conditions)) or 0)
    rows = list(
        session.scalars(
            select(AuditLog)
            .where(*conditions)
            .order_by(AuditLog.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    return rows, total
