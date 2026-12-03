"""Catalog: categories, products, recipes (DATABASE_SCHEMA §2.1)."""

from __future__ import annotations

from sqlalchemy import ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

# stock_mode values
STOCK_NONE = "none"
STOCK_SIMPLE = "simple"
STOCK_RECIPE = "recipe"


class ProductCategory(Base):
    __tablename__ = "product_categories"

    __table_args__ = (UniqueConstraint("cafe_id", "name", name="uq_product_categories_cafe_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_product_categories_cafe_id_cafes"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_archived: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    products: Mapped[list["Product"]] = relationship(back_populates="category")


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_products_cafe_id_cafes"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("product_categories.id"), nullable=True)
    unit: Mapped[str] = mapped_column(String(16), nullable=False, default="pcs")
    is_weighted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    selling_price_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    cost_price_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    stock_mode: Mapped[str] = mapped_column(String(16), nullable=False, default=STOCK_NONE)
    min_stock_milli: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_available: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    image_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_archived: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)

    category: Mapped[ProductCategory | None] = relationship(back_populates="products")
    recipe_items: Mapped[list["RecipeItem"]] = relationship(
        back_populates="product", foreign_keys="RecipeItem.product_id", cascade="all, delete-orphan"
    )


class RecipeItem(Base):
    __tablename__ = "recipe_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_recipe_items_cafe_id_cafes"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False, index=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    qty_milli: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str | None] = mapped_column(String(128), nullable=True)

    product: Mapped["Product"] = relationship(foreign_keys=[product_id], back_populates="recipe_items")
    ingredient: Mapped["Product"] = relationship(foreign_keys=[ingredient_id])

    __table_args__ = (
        UniqueConstraint("product_id", "ingredient_id", name="uq_recipe_product_ingredient"),
        Index("ix_recipe_items_ingredient", "ingredient_id"),
    )
