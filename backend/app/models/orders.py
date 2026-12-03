"""Orders & order items (DATABASE_SCHEMA §2.2). Immutable history: no deletes."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.catalog import Product
    from app.models.payments import Payment, Refund

# order status values
ORDER_OPEN = "open"
ORDER_AWAITING = "awaiting_payment"
ORDER_PAID = "paid"
ORDER_CANCELLED = "cancelled"

ACTIVE_ORDER_STATUSES = (ORDER_OPEN, ORDER_AWAITING)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        # O1: one active order per table
        Index(
            "uq_orders_one_active_per_table",
            "table_id",
            unique=True,
            sqlite_where=text("status IN ('open', 'awaiting_payment')"),
        ),
        Index("ix_orders_status", "status"),
        Index("ix_orders_shift_status", "shift_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_orders_cafe_id_cafes"), nullable=False, index=True
    )
    uuid: Mapped[str] = mapped_column(String(36), nullable=False, unique=True)
    table_id: Mapped[int | None] = mapped_column(ForeignKey("tables.id"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=ORDER_OPEN)
    shift_id: Mapped[int] = mapped_column(ForeignKey("cash_shifts.id"), nullable=False)
    opened_at: Mapped[str] = mapped_column(Text, nullable=False)
    closed_at: Mapped[str | None] = mapped_column(Text, nullable=True)
    subtotal_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    discount_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    discount_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    total_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    outstanding_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cancel_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)

    items: Mapped[list["OrderItem"]] = relationship(back_populates="order", cascade="all, delete-orphan")
    payments: Mapped[list["Payment"]] = relationship(back_populates="order")
    refunds: Mapped[list["Refund"]] = relationship(back_populates="order")


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (Index("ix_order_items_order", "order_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_order_items_cafe_id_cafes"), nullable=False, index=True
    )
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), nullable=False)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"), nullable=True)
    name_snapshot: Mapped[str] = mapped_column(String(128), nullable=False)
    unit_price_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    qty_milli: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_source: Mapped[str] = mapped_column(String(16), nullable=False, default="none")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    void_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)

    order: Mapped["Order"] = relationship(back_populates="items")
    product: Mapped["Product | None"] = relationship()
