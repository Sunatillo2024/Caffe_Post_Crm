"""Payments & refunds (DATABASE_SCHEMA §2.3). Immutable; corrections are reversals."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.orders import Order, OrderItem

PAYMENT_METHOD_CASH = "cash"
PAYMENT_METHOD_NON_CASH = "non_cash"


class PaymentMethod(Base):
    __tablename__ = "payment_methods"
    __table_args__ = (
        UniqueConstraint("cafe_id", "name", name="uq_payment_methods_cafe_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_payment_methods_cafe_id_cafes"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(32), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default=PAYMENT_METHOD_CASH)
    is_enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        Index("ix_payments_business_date", "business_date"),
        Index("ix_payments_order", "order_id"),
        Index("ix_payments_shift", "shift_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_payments_cafe_id_cafes"), nullable=False, index=True
    )
    uuid: Mapped[str] = mapped_column(String(36), nullable=False, unique=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), nullable=False)
    method_id: Mapped[int] = mapped_column(ForeignKey("payment_methods.id"), nullable=False)
    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    change_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    receipt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    shift_id: Mapped[int] = mapped_column(ForeignKey("cash_shifts.id"), nullable=False)
    business_date: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(32), nullable=True)

    order: Mapped["Order"] = relationship(back_populates="payments")
    method: Mapped[PaymentMethod] = relationship()


class Refund(Base):
    __tablename__ = "refunds"
    __table_args__ = (
        Index("ix_refunds_order", "order_id"),
        Index("ix_refunds_business_date", "business_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_refunds_cafe_id_cafes"), nullable=False, index=True
    )
    uuid: Mapped[str] = mapped_column(String(36), nullable=False, unique=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), nullable=False)
    payment_id: Mapped[int | None] = mapped_column(ForeignKey("payments.id"), nullable=True)
    shift_id: Mapped[int | None] = mapped_column(ForeignKey("cash_shifts.id"), nullable=True)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    total_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    restock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    receipt_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    business_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)

    order: Mapped["Order"] = relationship(back_populates="refunds")
    items: Mapped[list["RefundItem"]] = relationship(back_populates="refund", cascade="all, delete-orphan")


class RefundItem(Base):
    __tablename__ = "refund_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_refund_items_cafe_id_cafes"), nullable=False, index=True
    )
    refund_id: Mapped[int] = mapped_column(ForeignKey("refunds.id"), nullable=False)
    order_item_id: Mapped[int] = mapped_column(ForeignKey("order_items.id"), nullable=False)
    qty_milli: Mapped[int] = mapped_column(Integer, nullable=False)
    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False)

    refund: Mapped[Refund] = relationship(back_populates="items")
    order_item: Mapped[OrderItem] = relationship()
