"""Inventory: stock levels, the movement ledger and supplier purchases (S1–S6)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import tenant
from app.core.errors import NotFoundError, ValidationError
from app.core.money import from_decimal, qty_units, to_decimal, weighted_average_cost
from app.core.time import iso, now_local
from app.models.catalog import STOCK_SIMPLE, Product
from app.models.purchases import Supplier, SupplierPurchase, SupplierPurchaseItem
from app.models.stock import (
    MOVE_S_ADJ_IN,
    MOVE_S_ADJ_OUT,
    MOVE_S_OPENING,
    MOVE_S_PURCHASE,
    MOVE_S_WASTE,
    StockLevel,
    StockMovement,
)
from app.schemas.schemas import (
    PurchaseIn,
    PurchaseLineOut,
    PurchaseOut,
    StockAdjustIn,
    StockLevelOut,
    StockMovementOut,
)

ADJUST_TYPES = {
    "opening": MOVE_S_OPENING,
    "adjustment_in": MOVE_S_ADJ_IN,
    "adjustment_out": MOVE_S_ADJ_OUT,
    "waste": MOVE_S_WASTE,
}


def _value_minor(qty_milli: int, avg_cost_minor: int) -> int:
    return from_decimal(qty_units(qty_milli) * to_decimal(avg_cost_minor))


def _level(session: Session, product_id: int) -> StockLevel:
    level = session.get(StockLevel, product_id)
    if level is not None and level.cafe_id != tenant.cafe_id(session):
        level = None
    if level is None:
        level = StockLevel(
            cafe_id=tenant.cafe_id(session),
            product_id=product_id,
            qty_milli=0,
            avg_cost_minor=0,
            updated_at=iso(now_local()),
        )
        session.add(level)
        session.flush()
    return level


def list_levels(session: Session) -> list[StockLevelOut]:
    products = list(
        session.scalars(
            tenant.scoped(
                session,
                select(Product).where(
                    Product.is_archived == 0, Product.stock_mode == STOCK_SIMPLE
                ),
                Product,
            ).order_by(Product.name)
        )
    )
    levels = {
        l.product_id: l
        for l in session.scalars(
            tenant.scoped(session, select(StockLevel), StockLevel)
        )
    }
    out: list[StockLevelOut] = []
    for product in products:
        level = levels.get(product.id)
        qty = level.qty_milli if level else 0
        avg = level.avg_cost_minor if level else product.cost_price_minor
        out.append(
            StockLevelOut(
                product_id=product.id,
                name=product.name,
                unit=product.unit,
                stock_mode=product.stock_mode,
                qty_milli=qty,
                avg_cost_minor=avg,
                min_stock_milli=product.min_stock_milli,
                value_minor=_value_minor(qty, avg),
                is_low=product.min_stock_milli is not None and qty < product.min_stock_milli,
                updated_at=level.updated_at if level else None,
            )
        )
    return out


def list_movements(session: Session, *, limit: int = 100) -> list[StockMovementOut]:
    rows = list(
        session.scalars(
            tenant.scoped(
                session,
                select(StockMovement).order_by(StockMovement.id.desc()),
                StockMovement,
            ).limit(limit)
        )
    )
    products = {
        p.id: p for p in session.scalars(tenant.scoped(session, select(Product), Product))
    }
    return [
        StockMovementOut(
            id=m.id,
            product_id=m.product_id,
            product_name=products[m.product_id].name if m.product_id in products else "—",
            type=m.type,
            qty_delta_milli=m.qty_delta_milli,
            unit_cost_minor=m.unit_cost_minor,
            reason=m.reason,
            created_at=m.created_at,
            created_by=m.created_by,
        )
        for m in rows
    ]


def _require_stock_product(session: Session, product_id: int) -> Product:
    product = tenant.get_scoped(session, Product, product_id, "Товар")
    if product.is_archived:
        raise NotFoundError("Товар")
    if product.stock_mode != STOCK_SIMPLE:
        raise ValidationError(
            f"«{product.name}» — не складской товар: приход возможен только для складских товаров",
            [{"field": "product_id", "message": "товар должен быть складским"}],
        )
    return product


def create_purchase(session: Session, data: PurchaseIn, actor: str = "cashier") -> PurchaseOut:
    cafe_id = tenant.cafe_id(session)
    supplier = session.scalar(
        select(Supplier).where(
            Supplier.name == data.supplier_name, Supplier.cafe_id == cafe_id
        )
    )
    if supplier is None:
        supplier = Supplier(
            cafe_id=cafe_id, name=data.supplier_name, phone=data.supplier_phone
        )
        session.add(supplier)
        session.flush()
    elif data.supplier_phone:
        supplier.phone = data.supplier_phone

    now = iso(now_local())
    purchased_at = data.purchased_at or now
    purchase = SupplierPurchase(
        cafe_id=cafe_id,
        supplier_id=supplier.id,
        purchased_at=purchased_at,
        total_minor=0,
        note=data.note,
        created_at=now,
    )
    session.add(purchase)
    session.flush()

    lines: list[PurchaseLineOut] = []
    total = 0
    for line in data.items:
        product = _require_stock_product(session, line.product_id)
        line_total = _value_minor(line.qty_milli, line.unit_cost_minor)
        total += line_total
        session.add(
            SupplierPurchaseItem(
                cafe_id=cafe_id,
                purchase_id=purchase.id,
                product_id=product.id,
                qty_milli=line.qty_milli,
                unit_cost_minor=line.unit_cost_minor,
            )
        )
        level = _level(session, product.id)
        level.avg_cost_minor = weighted_average_cost(
            level.qty_milli, level.avg_cost_minor, line.qty_milli, line.unit_cost_minor
        )
        level.qty_milli += line.qty_milli
        level.updated_at = now
        session.add(
            StockMovement(
                cafe_id=cafe_id,
                product_id=product.id,
                type=MOVE_S_PURCHASE,
                qty_delta_milli=line.qty_milli,
                unit_cost_minor=line.unit_cost_minor,
                purchase_id=purchase.id,
                reason=f"Kirim: {supplier.name}",
                created_at=now,
                created_by=actor,
            )
        )
        lines.append(
            PurchaseLineOut(
                product_id=product.id,
                product_name=product.name,
                qty_milli=line.qty_milli,
                unit_cost_minor=line.unit_cost_minor,
                line_total_minor=line_total,
            )
        )

    purchase.total_minor = total
    session.flush()
    return PurchaseOut(
        id=purchase.id,
        supplier=supplier.name,
        purchased_at=purchase.purchased_at,
        total_minor=total,
        note=purchase.note,
        items=lines,
    )


def adjust_stock(
    session: Session, data: StockAdjustIn, actor: str = "cashier"
) -> StockMovementOut:
    product = _require_stock_product(session, data.product_id)
    move_type = ADJUST_TYPES[data.type]
    level = _level(session, product.id)
    delta = data.qty_milli if data.type in ("opening", "adjustment_in") else -data.qty_milli
    if level.qty_milli + delta < 0:
        raise ValidationError(
            f"Остаток «{product.name}» станет отрицательным (в наличии: {level.qty_milli / 1000:.3f})"
        )
    cost = data.unit_cost_minor or level.avg_cost_minor or product.cost_price_minor
    level.qty_milli += delta
    level.avg_cost_minor = cost
    level.updated_at = iso(now_local())
    movement = StockMovement(
        cafe_id=product.cafe_id,
        product_id=product.id,
        type=move_type,
        qty_delta_milli=delta,
        unit_cost_minor=cost,
        reason=data.reason,
        created_at=level.updated_at,
        created_by=actor,
    )
    session.add(movement)
    session.flush()
    return StockMovementOut(
        id=movement.id,
        product_id=product.id,
        product_name=product.name,
        type=movement.type,
        qty_delta_milli=movement.qty_delta_milli,
        unit_cost_minor=movement.unit_cost_minor,
        reason=movement.reason,
        created_at=movement.created_at,
        created_by=movement.created_by,
    )
