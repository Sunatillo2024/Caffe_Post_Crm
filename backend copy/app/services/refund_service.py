"""Refunds & payment history (master prompt §5, D-039).

Rules
-----
* A refund is an immutable reversal record; the original payment is never
  edited or deleted.
* The refunded amount can never exceed ``Σ payments − Σ refunds``.
* A refund is idempotent by client UUID: a retry returns the stored record.
* A cash refund writes a negative ``cash_movements`` row, so shift
  reconciliation includes it automatically.
* ``restock`` returns the selected order items to stock using ``sale_return``
  movements (recipe products return their ingredients).
"""

from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload

from app.core import tenant
from app.core.errors import (
    REFUND_EXCEEDED,
    ConflictError,
    ValidationError,
)
from app.core.money import line_total
from app.core.time import iso, now_local
from app.db import counters
from app.models.cash import MOVE_REFUND, CashMovement
from app.models.catalog import STOCK_RECIPE, STOCK_SIMPLE, Product, RecipeItem
from app.models.orders import Order, OrderItem
from app.models.payments import PAYMENT_METHOD_CASH, Payment, Refund, RefundItem
from app.models.stock import MOVE_S_SALE_RETURN, StockLevel, StockMovement
from app.models.tables import CafeTable
from app.schemas.schemas import (
    PaymentHistoryOut,
    RefundIn,
    RefundItemOut,
    RefundOut,
)
from app.services import cash_service


def _now() -> str:
    return iso(now_local())


def captured_minor(session: Session, order_id: int) -> int:
    return int(
        session.scalar(
            select(func.coalesce(func.sum(Payment.amount_minor), 0)).where(
                Payment.order_id == order_id
            )
        )
        or 0
    )


def refunded_minor(session: Session, order_id: int) -> int:
    return int(
        session.scalar(
            select(func.coalesce(func.sum(Refund.total_minor), 0)).where(
                Refund.order_id == order_id
            )
        )
        or 0
    )


def refundable_minor(session: Session, order_id: int) -> int:
    return max(0, captured_minor(session, order_id) - refunded_minor(session, order_id))


def _ensure_refund_matches(refund: Refund, order_id: int, data: RefundIn) -> None:
    same = refund.order_id == order_id
    if data.amount_minor is not None:
        same = same and refund.total_minor == data.amount_minor
    if not same:
        raise ConflictError(
            "IDEMPOTENCY_CONFLICT",
            "Этот UUID уже использован для другого возврата",
        )


def _refund_items(session: Session, refund: Refund) -> list[RefundItemOut]:
    rows = session.scalars(
        select(RefundItem)
        .where(
            RefundItem.refund_id == refund.id,
            RefundItem.cafe_id == refund.cafe_id,
        )
        .options(joinedload(RefundItem.order_item))
    ).all()
    return [
        RefundItemOut(
            order_item_id=row.order_item_id,
            name=row.order_item.name_snapshot if row.order_item else "—",
            qty_milli=row.qty_milli,
            amount_minor=row.amount_minor,
        )
        for row in rows
    ]


def refund_out(session: Session, refund: Refund) -> RefundOut:
    return RefundOut(
        id=refund.id,
        uuid=refund.uuid,
        order_id=refund.order_id,
        payment_id=refund.payment_id,
        reason=refund.reason,
        total_minor=refund.total_minor,
        restock=bool(refund.restock),
        receipt_number=refund.receipt_number,
        business_date=refund.business_date,
        created_by=refund.created_by,
        created_at=refund.created_at,
        items=_refund_items(session, refund),
    )


def _already_refunded_qty(session: Session, order_item_id: int) -> int:
    return int(
        session.scalar(
            select(func.coalesce(func.sum(RefundItem.qty_milli), 0)).where(
                RefundItem.order_item_id == order_item_id
            )
        )
        or 0
    )


def _restock(session: Session, order: Order, items: list[tuple[OrderItem, int]], actor: str, now: str) -> None:
    """Return sold quantities to stock (simple products and recipe ingredients)."""
    for order_item, qty_milli in items:
        if order_item.product_id is None:
            continue
        product = session.get(Product, order_item.product_id)
        if product is None or product.cafe_id != order.cafe_id:
            continue

        if product.stock_mode == STOCK_SIMPLE:
            _add_stock(session, product.id, qty_milli, order_item.unit_cost_minor, order, order_item, actor, now)
        elif product.stock_mode == STOCK_RECIPE:
            recipe_rows = session.scalars(
                select(RecipeItem).where(
                    RecipeItem.product_id == product.id,
                    RecipeItem.cafe_id == product.cafe_id,
                )
            ).all()
            for row in recipe_rows:
                # Ingredient quantity per sold unit, rounded to milli-units.
                ingredient_qty = (row.qty_milli * qty_milli + 500) // 1000
                if ingredient_qty <= 0:
                    continue
                level = session.get(StockLevel, row.ingredient_id)
                cost = level.avg_cost_minor if level else 0
                _add_stock(session, row.ingredient_id, ingredient_qty, cost, order, order_item, actor, now)


def _add_stock(
    session: Session,
    product_id: int,
    qty_milli: int,
    unit_cost_minor: int,
    order: Order,
    order_item: OrderItem,
    actor: str,
    now: str,
) -> None:
    level = session.get(StockLevel, product_id)
    if level is None or level.cafe_id != order.cafe_id:
        level = StockLevel(
            cafe_id=order.cafe_id,
            product_id=product_id,
            qty_milli=0,
            avg_cost_minor=unit_cost_minor,
            updated_at=now,
        )
        session.add(level)
    level.qty_milli += qty_milli
    level.updated_at = now
    session.add(
        StockMovement(
            cafe_id=order.cafe_id,
            product_id=product_id,
            type=MOVE_S_SALE_RETURN,
            qty_delta_milli=qty_milli,
            unit_cost_minor=unit_cost_minor,
            order_id=order.id,
            order_item_id=order_item.id,
            reason="Возврат по чеку",
            created_at=now,
            created_by=actor,
        )
    )


def create_refund(
    session: Session, order_id: int, data: RefundIn, actor: str = "cashier"
) -> tuple[Refund, bool]:
    """Create a refund atomically. Returns ``(refund, created)``."""
    order = tenant.get_scoped(session, Order, order_id, "Заказ")

    existing = session.scalar(
        select(Refund).where(
            Refund.uuid == data.uuid, Refund.cafe_id == order.cafe_id
        )
    )
    if existing is not None:
        _ensure_refund_matches(existing, order_id, data)
        return existing, False

    # Serialize refunds for this order before reading the ledger. SQLite takes
    # its write lock here; PostgreSQL locks the order row. Without this, two
    # concurrent refunds could both pass the captured-minus-refunded check and
    # over-refund (the same class of bug V-10 fixed for payments).
    session.execute(update(Order).where(Order.id == order_id).values(id=Order.id))

    captured = captured_minor(session, order_id)
    if captured <= 0:
        raise ConflictError(REFUND_EXCEEDED, "В этом заказе нет платежей для возврата")
    refundable = refundable_minor(session, order_id)

    # Resolve the lines being returned (optional). Quantities are capped by
    # what has not already been refunded for that line.
    resolved_items: list[tuple[OrderItem, int, int]] = []
    if data.items:
        for request_item in data.items:
            order_item = session.get(OrderItem, request_item.order_item_id)
            if order_item is None or order_item.order_id != order_id:
                raise ValidationError(
                    "Позиция заказа не найдена",
                    [{"field": "items", "message": f"позиция {request_item.order_item_id} не относится к этому заказу"}],
                )
            already = _already_refunded_qty(session, order_item.id)
            remaining = order_item.qty_milli - already
            if remaining <= 0:
                raise ConflictError(REFUND_EXCEEDED, "Эта позиция уже возвращена")
            qty = min(request_item.qty_milli, remaining)
            amount = line_total(order_item.unit_price_minor, qty)
            resolved_items.append((order_item, qty, amount))

    items_total = sum(amount for _, _, amount in resolved_items)
    if data.amount_minor is not None:
        amount = data.amount_minor
        if resolved_items and items_total != amount:
            raise ValidationError(
                "Сумма возврата не совпадает с суммой позиций",
                [{"field": "amount_minor", "message": f"ожидалось {items_total}"}],
            )
    elif resolved_items:
        amount = items_total
    else:
        amount = refundable

    if amount <= 0:
        raise ValidationError("Сумма возврата должна быть больше нуля")
    if amount > refundable:
        raise ConflictError(
            REFUND_EXCEEDED,
            f"Сумма возврата не может превышать доступный остаток ({refundable / 100:.2f})",
        )

    shift = cash_service.get_open_shift(session)
    if shift is None:
        raise ConflictError("NO_OPEN_SHIFT", "Смена не открыта — для возврата откройте смену")

    # Choose the payment the refund reverses (for the method and cash ledger).
    if data.payment_id is not None:
        payment = session.get(Payment, data.payment_id)
        if (
            payment is None
            or payment.order_id != order_id
            or payment.cafe_id != order.cafe_id
        ):
            raise ValidationError(
                "Платёж не найден",
                [{"field": "payment_id", "message": "не относится к этому заказу"}],
            )
    else:
        payment = session.scalar(
            select(Payment).where(Payment.order_id == order_id).order_by(Payment.id.desc())
        )
    if payment is None:  # pragma: no cover - captured > 0 guarantees a payment
        raise ConflictError(REFUND_EXCEEDED, "Платёж для возврата не найден")

    now = _now()
    receipt_number = counters.next_value(session, "receipt")
    refund = Refund(
        cafe_id=order.cafe_id,
        uuid=data.uuid,
        order_id=order_id,
        payment_id=payment.id,
        shift_id=shift.id,
        reason=data.reason.strip(),
        total_minor=amount,
        restock=int(data.restock),
        receipt_number=receipt_number,
        business_date=shift.business_date,
        created_by=actor,
        created_at=now,
    )
    session.add(refund)
    session.flush()

    for order_item, qty, line_amount in resolved_items:
        session.add(
            RefundItem(
                cafe_id=order.cafe_id,
                refund_id=refund.id,
                order_item_id=order_item.id,
                qty_milli=qty,
                amount_minor=line_amount,
            )
        )

    # Cash is money leaving the drawer; non-cash refunds do not move the register.
    if payment.method is not None and payment.method.kind == PAYMENT_METHOD_CASH:
        session.add(
            CashMovement(
                cafe_id=order.cafe_id,
                shift_id=shift.id,
                type=MOVE_REFUND,
                amount_minor=-amount,
                refund_id=refund.id,
                reason=refund.reason,
                created_at=now,
                created_by=actor,
            )
        )

    if data.restock and resolved_items:
        _restock(
            session,
            order,
            [(order_item, qty) for order_item, qty, _ in resolved_items],
            actor,
            now,
        )

    session.flush()
    return refund, True


def list_refunds(session: Session, order_id: int) -> list[RefundOut]:
    tenant.get_scoped(session, Order, order_id, "Заказ")
    rows = session.scalars(
        select(Refund)
        .where(
            Refund.order_id == order_id,
            Refund.cafe_id == tenant.cafe_id(session),
        )
        .order_by(Refund.id.desc())
    ).all()
    return [refund_out(session, row) for row in rows]


def list_payment_history(
    session: Session,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    method_id: int | None = None,
    q: str | None = None,
    limit: int = 200,
) -> list[PaymentHistoryOut]:
    stmt = (
        tenant.scoped(
            session,
            select(Payment).options(joinedload(Payment.method), joinedload(Payment.order)),
            Payment,
        )
        .order_by(Payment.id.desc())
        .limit(max(1, min(limit, 500)))
    )
    if date_from:
        stmt = stmt.where(Payment.business_date >= date_from)
    if date_to:
        stmt = stmt.where(Payment.business_date <= date_to)
    if method_id is not None:
        stmt = stmt.where(Payment.method_id == method_id)
    payments = list(session.scalars(stmt).unique())

    # Table numbers for the order rows.
    table_ids = {p.order.table_id for p in payments if p.order and p.order.table_id is not None}
    tables = {
        t.id: t.number
        for t in session.scalars(
            select(CafeTable).where(
                CafeTable.id.in_(table_ids),
                CafeTable.cafe_id == tenant.cafe_id(session),
            )
        ).all()
    } if table_ids else {}

    # Refunded amount per payment (refunds always store the reversed payment).
    refunded = {
        pid: int(total)
        for pid, total in session.execute(
            select(Refund.payment_id, func.coalesce(func.sum(Refund.total_minor), 0))
            .where(
                Refund.payment_id.is_not(None),
                Refund.cafe_id == tenant.cafe_id(session),
            )
            .group_by(Refund.payment_id)
        ).all()
    }

    needle = q.strip().lower() if q else None
    rows: list[PaymentHistoryOut] = []
    for p in payments:
        if needle:
            haystack = f"{p.receipt_number} {p.order_id} {p.method.name if p.method else ''}".lower()
            if needle not in haystack:
                continue
        rows.append(
            PaymentHistoryOut(
                id=p.id,
                order_id=p.order_id,
                table_number=tables.get(p.order.table_id) if p.order else None,
                receipt_number=p.receipt_number,
                business_date=p.business_date,
                method_id=p.method_id,
                method_name=p.method.name if p.method else "—",
                method_kind=p.method.kind if p.method else "—",
                amount_minor=p.amount_minor,
                change_minor=p.change_minor,
                refunded_minor=refunded.get(p.id, 0),
                created_at=p.created_at,
                created_by=p.created_by,
            )
        )
    return rows
