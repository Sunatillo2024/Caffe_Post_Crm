"""Suppliers & purchases (DATABASE_SCHEMA §2.4)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.catalog import Product


class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = (UniqueConstraint("cafe_id", "name", name="uq_suppliers_cafe_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_suppliers_cafe_id_cafes"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_archived: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class SupplierPurchase(Base):
    __tablename__ = "supplier_purchases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_supplier_purchases_cafe_id_cafes"),
        nullable=False,
        index=True,
    )
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    purchased_at: Mapped[str] = mapped_column(Text, nullable=False)
    total_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)

    supplier: Mapped[Supplier] = relationship()
    items: Mapped[list["SupplierPurchaseItem"]] = relationship(back_populates="purchase", cascade="all, delete-orphan")


class SupplierPurchaseItem(Base):
    __tablename__ = "supplier_purchase_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_supplier_purchase_items_cafe_id_cafes"),
        nullable=False,
        index=True,
    )
    purchase_id: Mapped[int] = mapped_column(ForeignKey("supplier_purchases.id"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    qty_milli: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost_minor: Mapped[int] = mapped_column(Integer, nullable=False)

    purchase: Mapped[SupplierPurchase] = relationship(back_populates="items")
    product: Mapped[Product] = relationship()
