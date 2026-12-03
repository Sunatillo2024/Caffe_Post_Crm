"""Stock ledger & levels (DATABASE_SCHEMA §2.4). Movements are immutable."""

from __future__ import annotations

from sqlalchemy import ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

# stock movement types
MOVE_S_OPENING = "opening"
MOVE_S_PURCHASE = "purchase"
MOVE_S_SALE = "sale"
MOVE_S_CONSUMPTION = "consumption"
MOVE_S_SALE_RETURN = "sale_return"
MOVE_S_ADJ_IN = "adjustment_in"
MOVE_S_ADJ_OUT = "adjustment_out"
MOVE_S_WASTE = "waste"


class StockLevel(Base):
    __tablename__ = "stock_levels"

    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), primary_key=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_stock_levels_cafe_id_cafes"), nullable=False, index=True
    )
    qty_milli: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avg_cost_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # per base unit
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)


class StockMovement(Base):
    __tablename__ = "stock_movements"
    __table_args__ = (
        Index("ix_stock_movements_product_time", "product_id", "created_at"),
        Index("ix_stock_movements_type_time", "type", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_stock_movements_cafe_id_cafes"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    type: Mapped[str] = mapped_column(String(24), nullable=False)
    qty_delta_milli: Mapped[int] = mapped_column(Integer, nullable=False)  # signed
    unit_cost_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), nullable=True)
    order_item_id: Mapped[int | None] = mapped_column(ForeignKey("order_items.id"), nullable=True)
    purchase_id: Mapped[int | None] = mapped_column(ForeignKey("supplier_purchases.id"), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[str] = mapped_column(String(32), nullable=False, default="cashier")
