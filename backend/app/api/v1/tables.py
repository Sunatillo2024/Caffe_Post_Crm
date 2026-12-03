"""Tables endpoints (API_CONTRACT §2.2) — status is always derived."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_cafe_owner, require_token
from app.db.session import get_session
from app.models.auth import User
from app.schemas.schemas import OrderHistoryOut, TableCreate, TableOut, TableUpdate
from app.services import audit_service, table_service

router = APIRouter(
    prefix="/tables",
    tags=["tables"],
    dependencies=[Depends(require_token), Depends(require_cafe_owner)],
)


@router.get("", response_model=list[TableOut])
def list_tables(
    q: str | None = Query(default=None),
    status: str | None = Query(default=None),
    session: Session = Depends(get_session),
) -> list[TableOut]:
    return table_service.list_tables(session, q=q, status=status)


@router.post("", response_model=TableOut, status_code=201)
def create_table(
    data: TableCreate,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> TableOut:
    table = table_service.create_table(session, data)
    audit_service.record(
        session,
        "table.created",
        entity_type="table",
        entity_id=table.id,
        payload=data.model_dump(mode="json"),
        actor=user.username,
    )
    session.flush()
    return table_service.get_table(session, table.id)


@router.get("/{table_id}", response_model=TableOut)
def get_table(table_id: int, session: Session = Depends(get_session)) -> TableOut:
    return table_service.get_table(session, table_id)


@router.get("/{table_id}/orders", response_model=OrderHistoryOut)
def table_orders(
    table_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
) -> OrderHistoryOut:
    return table_service.table_order_history(session, table_id, limit=limit, offset=offset)


@router.put("/{table_id}", response_model=TableOut)
def update_table(
    table_id: int,
    data: TableUpdate,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> TableOut:
    table = table_service.update_table(session, table_id, data)
    audit_service.record(
        session,
        "table.updated",
        entity_type="table",
        entity_id=table.id,
        payload=data.model_dump(exclude_unset=True, mode="json"),
        actor=user.username,
    )
    session.flush()
    return table_service.get_table(session, table_id)


@router.delete("/{table_id}", response_model=TableOut)
def delete_table(
    table_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> TableOut:
    table_service.delete_table(session, table_id)
    audit_service.record(
        session,
        "table.deactivated",
        entity_type="table",
        entity_id=table_id,
        actor=user.username,
    )
    session.flush()
    return table_service.get_table(session, table_id)
