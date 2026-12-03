"""Catalog service: categories, products, recipes (BUSINESS_RULES M5/M6)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core import tenant
from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.money import from_decimal, qty_units, to_decimal
from app.core.time import iso, now_local
from app.models.catalog import STOCK_RECIPE, STOCK_SIMPLE, Product, ProductCategory, RecipeItem
from app.models.stock import StockLevel
from app.schemas.schemas import (
    CategoryCreate,
    CategoryUpdate,
    ProductCreate,
    ProductUpdate,
    RecipeItemIn,
)

# ---------------- Categories ----------------


def list_categories(session: Session, include_archived: bool = False) -> list[ProductCategory]:
    stmt = tenant.scoped(
        session,
        select(ProductCategory).order_by(ProductCategory.sort, ProductCategory.id),
        ProductCategory,
    )
    if not include_archived:
        stmt = stmt.where(ProductCategory.is_archived == 0)
    return list(session.scalars(stmt))


def create_category(session: Session, data: CategoryCreate) -> ProductCategory:
    cafe_id = tenant.cafe_id(session)
    if session.scalar(
        select(ProductCategory).where(
            ProductCategory.name == data.name, ProductCategory.cafe_id == cafe_id
        )
    ):
        raise ConflictError("DUPLICATE_CATEGORY", "Категория с таким названием уже существует")
    cat = ProductCategory(cafe_id=cafe_id, name=data.name, sort=data.sort, is_archived=0)
    session.add(cat)
    session.flush()
    return cat


def update_category(session: Session, category_id: int, data: CategoryUpdate) -> ProductCategory:
    cat = tenant.get_scoped(session, ProductCategory, category_id, "Категория")
    if data.name is not None:
        dupe = session.scalar(
            select(ProductCategory).where(
                ProductCategory.name == data.name,
                ProductCategory.cafe_id == cat.cafe_id,
                ProductCategory.id != category_id,
            )
        )
        if dupe:
            raise ConflictError("DUPLICATE_CATEGORY", "Категория с таким названием уже существует")
        cat.name = data.name
    if data.sort is not None:
        cat.sort = data.sort
    if data.is_archived is not None:
        cat.is_archived = int(data.is_archived)
    session.flush()
    return cat


# ---------------- Products ----------------


def list_products(
    session: Session,
    *,
    category_id: int | None = None,
    available_only: bool = False,
    include_archived: bool = False,
    q: str | None = None,
    stock_mode: str | None = None,
    low_stock: bool = False,
) -> list[Product]:
    stmt = tenant.scoped(session, select(Product).order_by(Product.name), Product)
    if low_stock:
        stmt = stmt.outerjoin(StockLevel, StockLevel.product_id == Product.id)
    if category_id is not None:
        stmt = stmt.where(Product.category_id == category_id)
    if available_only:
        stmt = stmt.where(Product.is_available == 1)
    if not include_archived:
        stmt = stmt.where(Product.is_archived == 0)
    if q:
        stmt = stmt.where(Product.name.ilike(f"%{q}%"))
    if stock_mode:
        stmt = stmt.where(Product.stock_mode == stock_mode)
    if low_stock:
        stmt = stmt.where(
            Product.min_stock_milli.is_not(None),
            func.coalesce(StockLevel.qty_milli, 0) < Product.min_stock_milli,
        )
    return list(session.scalars(stmt))


def get_product(session: Session, product_id: int) -> Product:
    p = tenant.get_scoped(session, Product, product_id, "Товар")
    if p.is_archived:
        raise NotFoundError("Товар")
    return p


def create_product(session: Session, data: ProductCreate) -> Product:
    cafe_id = tenant.cafe_id(session)
    if session.scalar(
        select(Product).where(
            Product.name == data.name,
            Product.is_archived == 0,
            Product.cafe_id == cafe_id,
        )
    ):
        raise ConflictError("DUPLICATE_PRODUCT", "Товар с таким названием уже существует")
    if data.category_id is not None and tenant.get_scoped_or_none(
        session, ProductCategory, data.category_id
    ) is None:
        raise ValidationError(
            "Категория не найдена", [{"field": "category_id", "message": "категория не существует"}]
        )
    now = iso(now_local())
    p = Product(
        cafe_id=cafe_id,
        name=data.name,
        category_id=data.category_id,
        unit=data.unit,
        is_weighted=int(data.is_weighted),
        selling_price_minor=data.selling_price_minor,
        cost_price_minor=data.cost_price_minor,
        stock_mode=data.stock_mode,
        min_stock_milli=data.min_stock_milli,
        is_available=int(data.is_available),
        image_path=data.image_path,
        is_archived=0,
        created_at=now,
        updated_at=now,
    )
    session.add(p)
    session.flush()
    return p


def update_product(session: Session, product_id: int, data: ProductUpdate) -> Product:
    p = get_product(session, product_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("name"):
        dupe = session.scalar(
            select(Product).where(
                Product.name == changes["name"],
                Product.is_archived == 0,
                Product.cafe_id == p.cafe_id,
                Product.id != product_id,
            )
        )
        if dupe:
            raise ConflictError("DUPLICATE_PRODUCT", "Товар с таким названием уже существует")
    category_id = changes.get("category_id")
    if category_id is not None and tenant.get_scoped_or_none(
        session, ProductCategory, category_id
    ) is None:
        raise ValidationError(
            "Категория не найдена", [{"field": "category_id", "message": "категория не существует"}]
        )
    for field, value in changes.items():
        if field == "is_archived":
            p.is_archived = int(value)
        elif isinstance(value, bool):
            setattr(p, field, int(value))
        else:
            setattr(p, field, value)
    p.updated_at = iso(now_local())
    session.flush()
    return p


# ---------------- Recipes ----------------


def get_recipe(session: Session, product_id: int) -> tuple[list[RecipeItem], int]:
    product = get_product(session, product_id)
    if product.stock_mode != STOCK_RECIPE:
        raise ValidationError("У этого товара нет рецепта")
    items = list(
        session.scalars(
            select(RecipeItem)
            .options(joinedload(RecipeItem.ingredient))
            .where(RecipeItem.product_id == product_id, RecipeItem.cafe_id == product.cafe_id)
        )
    )
    return items, recipe_cost_minor(session, items)


def set_recipe(session: Session, product_id: int, items: list[RecipeItemIn]) -> tuple[list[RecipeItem], int]:
    product = get_product(session, product_id)
    if product.stock_mode != STOCK_RECIPE:
        raise ValidationError("Рецепт можно добавить только товару с типом учёта «Рецепт»")
    existing = {
        i.ingredient_id: i
        for i in session.scalars(
            select(RecipeItem).where(
                RecipeItem.product_id == product_id, RecipeItem.cafe_id == product.cafe_id
            )
        )
    }
    keep = {item.ingredient_id for item in items}
    for stale_id, stale in existing.items():
        if stale_id not in keep:
            session.delete(stale)
    for item in items:
        ingredient = session.get(Product, item.ingredient_id)
        if (
            ingredient is None
            or ingredient.is_archived
            or ingredient.cafe_id != product.cafe_id
        ):
            raise ValidationError(f"Ингредиент не найден: id={item.ingredient_id}")
        if ingredient.stock_mode != STOCK_SIMPLE:
            raise ValidationError(
                f"«{ingredient.name}» — не складской товар и не может быть ингредиентом",
                [{"field": "ingredient_id", "message": "ингредиент должен быть складским товаром"}],
            )
        if item.ingredient_id == product_id:
            raise ValidationError("Товар не может быть собственным ингредиентом")
        if item.ingredient_id in existing:
            existing[item.ingredient_id].qty_milli = item.qty_milli
        else:
            session.add(
                RecipeItem(
                    cafe_id=product.cafe_id,
                    product_id=product_id,
                    ingredient_id=item.ingredient_id,
                    qty_milli=item.qty_milli,
                )
            )
    session.flush()
    return get_recipe(session, product_id)


def recipe_cost_minor(session: Session, items: list[RecipeItem]) -> int:
    """BUSINESS_RULES §7: recipe cost = Σ ingredient_qty × ingredient WAC (Decimal math, M4)."""
    total = 0
    for item in items:
        level = session.get(StockLevel, item.ingredient_id)
        cost = level.avg_cost_minor if level else item.ingredient.cost_price_minor
        total += from_decimal(qty_units(item.qty_milli) * to_decimal(cost))
    return total
