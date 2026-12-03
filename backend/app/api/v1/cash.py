"""Cash register endpoints (API_CONTRACT §2.8, BUSINESS_RULES §10)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_cafe_owner, require_token
from app.core.errors import NO_OPEN_SHIFT, ConflictError
from app.db.session import get_session
from app.models.auth import User
from app.models.cash import MOVE_ADJ_IN, MOVE_ADJ_OUT, CashMovement
from app.schemas.schemas import (
    CashMovementOut,
    CashRegisterOut,
    ShiftCloseIn,
    ShiftDetailOut,
    ShiftOpenIn,
    ShiftOut,
)
from app.services import audit_service, cash_service

router = APIRouter(
    tags=["cash"],
    dependencies=[Depends(require_token), Depends(require_cafe_owner)],
)


class AdjustmentIn(BaseModel):
    type: Literal["adjustment_in", "adjustment_out"]
    amount_minor: int = Field(gt=0)
    reason: str = Field(min_length=1, max_length=255)


@router.get("/cash-shifts/current", response_model=ShiftOut | None)
def current_shift(session: Session = Depends(get_session)) -> ShiftOut | None:
    shift = cash_service.get_open_shift(session)
    return cash_service.shift_out(shift) if shift else None


@router.post("/cash-shifts/open", response_model=ShiftOut, status_code=201)
def open_shift(
    data: ShiftOpenIn,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> ShiftOut:
    shift = cash_service.open_shift(session, data, actor=user.username)
    audit_service.record(
        session,
        "shift.opened",
        entity_type="cash_shift",
        entity_id=shift.id,
        payload={"opening_balance_minor": data.opening_balance_minor},
        actor=user.username,
    )
    session.flush()
    return cash_service.shift_out(shift)


@router.post("/cash-shifts/close", response_model=ShiftOut)
def close_shift(
    data: ShiftCloseIn,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> ShiftOut:
    shift = cash_service.close_shift(session, data)
    audit_service.record(
        session,
        "shift.closed",
        entity_type="cash_shift",
        entity_id=shift.id,
        payload={
            "counted_closing_minor": data.counted_closing_minor,
            "difference_minor": shift.difference_minor,
        },
        actor=user.username,
    )
    session.flush()
    return shift


@router.get("/cash-shifts", response_model=list[ShiftOut])
def list_shifts(
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    session: Session = Depends(get_session),
) -> list[ShiftOut]:
    return cash_service.list_shifts(session, date_from=date_from, date_to=date_to)


@router.get("/cash-shifts/{shift_id}", response_model=ShiftDetailOut)
def shift_detail(shift_id: int, session: Session = Depends(get_session)) -> ShiftDetailOut:
    return cash_service.shift_detail(session, shift_id)


@router.get("/cash-register", response_model=CashRegisterOut)
def register(session: Session = Depends(get_session)) -> CashRegisterOut:
    shift = cash_service.get_open_shift(session)
    if shift is None:
        raise ConflictError(NO_OPEN_SHIFT, "Смена не открыта — сначала откройте смену")
    movements = list(
        session.scalars(
            select(CashMovement)
            .where(
                CashMovement.shift_id == shift.id,
                CashMovement.cafe_id == shift.cafe_id,
            )
            .order_by(CashMovement.id)
        )
    )
    return CashRegisterOut(
        shift=cash_service.shift_out(shift),
        expected_balance_minor=cash_service.expected_balance(session, shift),
        movements=movements,
    )


@router.post("/cash-register/adjustments", response_model=CashMovementOut, status_code=201)
def adjustment(
    data: AdjustmentIn,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> CashMovementOut:
    kind = MOVE_ADJ_IN if data.type == "adjustment_in" else MOVE_ADJ_OUT
    movement = cash_service.cash_adjustment(
        session, kind, data.amount_minor, data.reason, actor=user.username
    )
    audit_service.record(
        session,
        "cash.adjusted",
        entity_type="cash_shift",
        entity_id=movement.shift_id,
        payload={"type": data.type, "amount_minor": data.amount_minor, "reason": data.reason},
        actor=user.username,
    )
    session.flush()
    return movement
