"""Cash shift service (BUSINESS_RULES §10, C1–C3)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import tenant
from app.core.errors import (
    NO_OPEN_SHIFT,
    SHIFT_ALREADY_OPEN,
    ConflictError,
    ValidationError,
)
from app.core.time import iso, now_local, today_business_date
from app.models.cash import (
    MOVE_ADJ_IN,
    MOVE_ADJ_OUT,
    MOVE_OPENING,
    SHIFT_CLOSED,
    SHIFT_OPEN,
    CashMovement,
    CashShift,
)
from app.schemas.schemas import ShiftCloseIn, ShiftDetailOut, ShiftOpenIn, ShiftOut


def get_open_shift(session: Session) -> CashShift | None:
    return session.scalar(
        tenant.scoped(session, select(CashShift).where(CashShift.status == SHIFT_OPEN), CashShift)
    )


def require_open_shift(session: Session) -> CashShift:
    shift = get_open_shift(session)
    if shift is None:
        raise ConflictError(NO_OPEN_SHIFT, "Смена не открыта — сначала откройте смену")
    return shift


def open_shift(session: Session, data: ShiftOpenIn, actor: str = "cashier") -> CashShift:
    if get_open_shift(session) is not None:
        raise ConflictError(SHIFT_ALREADY_OPEN, "Смена уже открыта")
    now = now_local()
    shift = CashShift(
        cafe_id=tenant.cafe_id(session),
        business_date=today_business_date().isoformat(),
        status=SHIFT_OPEN,
        opened_at=iso(now),
        opening_balance_minor=data.opening_balance_minor,
    )
    session.add(shift)
    session.flush()
    session.add(
        CashMovement(
            cafe_id=shift.cafe_id,
            shift_id=shift.id,
            type=MOVE_OPENING,
            amount_minor=data.opening_balance_minor,
            created_at=iso(now),
            created_by=actor,
        )
    )
    session.flush()
    return shift


def close_shift(session: Session, data: ShiftCloseIn) -> ShiftOut:
    """C2: compute expected from the ledger, record counted + difference."""
    shift = require_open_shift(session)
    expected = expected_balance(session, shift)
    shift.status = SHIFT_CLOSED
    shift.closed_at = iso(now_local())
    shift.counted_closing_minor = data.counted_closing_minor
    shift.expected_closing_minor = expected
    shift.difference_minor = data.counted_closing_minor - expected
    shift.note = data.note
    session.flush()
    return shift_out(shift)


def expected_balance(session: Session, shift: CashShift) -> int:
    """Σ of all ledger rows for the shift (signed)."""
    return int(
        session.scalar(
            select(func.coalesce(func.sum(CashMovement.amount_minor), 0)).where(
                CashMovement.shift_id == shift.id
            )
        )
        or 0
    )


def list_shifts(
    session: Session, *, date_from: str | None = None, date_to: str | None = None
) -> list[ShiftOut]:
    stmt = tenant.scoped(
        session, select(CashShift).order_by(CashShift.id.desc()), CashShift
    )
    if date_from:
        stmt = stmt.where(CashShift.business_date >= date_from)
    if date_to:
        stmt = stmt.where(CashShift.business_date <= date_to)
    return [shift_out(s) for s in session.scalars(stmt)]


def shift_out(shift: CashShift) -> ShiftOut:
    return ShiftOut(
        id=shift.id,
        business_date=shift.business_date,
        status=shift.status,
        opened_at=shift.opened_at,
        closed_at=shift.closed_at,
        opening_balance_minor=shift.opening_balance_minor,
        counted_closing_minor=shift.counted_closing_minor,
        expected_closing_minor=shift.expected_closing_minor,
        difference_minor=shift.difference_minor,
        note=shift.note,
    )


def shift_detail(session: Session, shift_id: int) -> ShiftDetailOut:
    shift = tenant.get_scoped(session, CashShift, shift_id, "Смена")
    session.refresh(shift, ["movements"])
    return ShiftDetailOut(**shift_out(shift).model_dump(), movements=shift.movements)


def cash_adjustment(
    session: Session,
    kind: str,
    amount_minor: int,
    reason: str,
    actor: str = "cashier",
) -> CashMovement:
    """In/out register correction with mandatory reason (C1 ledger rule)."""
    if kind not in (MOVE_ADJ_IN, MOVE_ADJ_OUT):
        raise ValidationError("Неизвестный тип корректировки")
    if amount_minor <= 0:
        raise ValidationError("Сумма должна быть положительной")
    if not reason.strip():
        raise ValidationError("Причина обязательна", [{"field": "reason", "message": "нужно указать причину"}])
    shift = require_open_shift(session)
    move = CashMovement(
        cafe_id=shift.cafe_id,
        shift_id=shift.id,
        type=kind,
        amount_minor=amount_minor if kind == MOVE_ADJ_IN else -amount_minor,
        reason=reason,
        created_at=iso(now_local()),
        created_by=actor,
    )
    session.add(move)
    session.flush()
    return move
