"""Cash register: shifts & the immutable movement ledger (DATABASE_SCHEMA §2.5)."""

from __future__ import annotations

from sqlalchemy import ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

SHIFT_OPEN = "open"
SHIFT_CLOSED = "closed"

# cash movement types
MOVE_OPENING = "opening"
MOVE_PAYMENT = "payment"
MOVE_REFUND = "refund"
MOVE_CHANGE = "change_given"
MOVE_EXPENSE = "expense"
MOVE_ADJ_IN = "adjustment_in"
MOVE_ADJ_OUT = "adjustment_out"


class CashShift(Base):
    __tablename__ = "cash_shifts"
    __table_args__ = (
        # C1: one open shift at a time
        Index(
            "uq_cash_shifts_one_open_per_cafe",
            "cafe_id",
            unique=True,
            sqlite_where=text("status = 'open'"),
        ),
        Index("ix_cash_shifts_cafe_date", "cafe_id", "business_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_cash_shifts_cafe_id_cafes"), nullable=False, index=True
    )
    business_date: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=SHIFT_OPEN)
    opened_at: Mapped[str] = mapped_column(Text, nullable=False)
    closed_at: Mapped[str | None] = mapped_column(Text, nullable=True)
    opening_balance_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    counted_closing_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    expected_closing_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    difference_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)

    movements: Mapped[list["CashMovement"]] = relationship(back_populates="shift")


class CashMovement(Base):
    __tablename__ = "cash_movements"
    __table_args__ = (Index("ix_cash_movements_shift", "shift_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_cash_movements_cafe_id_cafes"), nullable=False, index=True
    )
    shift_id: Mapped[int] = mapped_column(ForeignKey("cash_shifts.id"), nullable=False)
    type: Mapped[str] = mapped_column(String(24), nullable=False)
    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False)  # signed
    payment_id: Mapped[int | None] = mapped_column(ForeignKey("payments.id"), nullable=True)
    refund_id: Mapped[int | None] = mapped_column(ForeignKey("refunds.id"), nullable=True)
    expense_id: Mapped[int | None] = mapped_column(ForeignKey("expenses.id"), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[str] = mapped_column(String(32), nullable=False, default="cashier")

    shift: Mapped["CashShift"] = relationship(back_populates="movements")
