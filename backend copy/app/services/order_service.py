"""Order lifecycle — open → items → bill → payment → receipt (BUSINESS_RULES §3–§8).

All money and quantity arithmetic goes through `app.core.money`; stock is
consumed once per order at close (S4) and the receipt number comes from the
transactional counter, never from a computed maximum.
"""

from __future__ import annotations

import uuid
from collections import defaultdict

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core import tenant
from app.core.errors import (
    DISCOUNT_PIN_REQUIRED,
    IDEMPOTENCY_CONFLICT,
    INVALID_DISCOUNT_PIN,
    NEGATIVE_STOCK,
    ORDER_NOT_PAYABLE,
    OUTSTANDING_EXCEEDED,
    ConflictError,
    DomainError,
    NotFoundError,
    ValidationError,
)
from app.core.money import from_decimal, line_total, qty_units
from app.core.security import verify_pin
from app.core.time import iso, now_local
from app.db import counters
from app.models.cash import MOVE_CHANGE, MOVE_PAYMENT, SHIFT_OPEN, CashMovement, CashShift
from app.models.catalog import STOCK_RECIPE, STOCK_SIMPLE, Product, RecipeItem
from app.models.orders import (
    ACTIVE_ORDER_STATUSES,
    ORDER_AWAITING,
    ORDER_CANCELLED,
    ORDER_OPEN,
    ORDER_PAID,
    Order,
    OrderItem,
)
from app.models.payments import PAYMENT_METHOD_CASH, Payment, PaymentMethod, Refund
from app.models.stock import MOVE_S_CONSUMPTION, MOVE_S_SALE, StockLevel, StockMovement
from app.models.tables import CafeTable
from app.schemas.schemas import (
    DiscountIn,
    OrderItemIn,
    OrderItemOut,
    OrderOut,
    OrderPaymentOut,
    OrderQtyIn,
    PaymentIn,
    ReceiptLineOut,
    ReceiptOut,
    ReceiptPaymentOut,
)
from app.services import cash_service, catalog_service, settings_service

ITEM_ACTIVE = "active"
ITEM_VOIDED = "voided"


# ---------------- internals ----------------


def _now() -> str:
    return iso(now_local())


def _recalc(order: Order) -> None:
    subtotal = sum(i.line_total_minor for i in order.items if i.status == ITEM_ACTIVE)
    paid = sum(p.amount_minor for p in order.payments) - sum(r.total_minor for r in order.refunds)
    order.subtotal_minor = subtotal
    order.total_minor = max(0, subtotal - order.discount_minor)
    order.outstanding_minor = max(0, order.total_minor - paid)


def _order_query():
    return select(Order).options(
        selectinload(Order.items),
        selectinload(Order.payments).joinedload(Payment.method),
        selectinload(Order.refunds),
    )


def get_order(session: Session, order_id: int) -> Order:
    order = session.scalar(
        tenant.scoped(session, _order_query().where(Order.id == order_id), Order)
    )
    if order is None:
        raise NotFoundError("Заказ")
    return order


def order_out(session: Session, order: Order) -> OrderOut:
    table = tenant.get_scoped_or_none(session, CafeTable, order.table_id)
    paid = sum(p.amount_minor for p in order.payments) - sum(r.total_minor for r in order.refunds)
    items = [
        OrderItemOut(
            id=i.id,
            product_id=i.product_id,
            name=i.name_snapshot,
            unit_price_minor=i.unit_price_minor,
            qty_milli=i.qty_milli,
            line_total_minor=i.line_total_minor,
            unit_cost_minor=i.unit_cost_minor,
            cost_source=i.cost_source,
            status=i.status,
            void_reason=i.void_reason,
            note=i.note,
            created_at=i.created_at,
        )
        for i in order.items
    ]
    payments = [
        OrderPaymentOut(
            id=p.id,
            method_id=p.method_id,
            method_name=p.method.name,
            method_kind=p.method.kind,
            amount_minor=p.amount_minor,
            change_minor=p.change_minor,
            receipt_number=p.receipt_number,
            created_at=p.created_at,
        )
        for p in order.payments
    ]
    return OrderOut(
        id=order.id,
        table_id=order.table_id,
        table_number=table.number if table else None,
        status=order.status,
        opened_at=order.opened_at,
        closed_at=order.closed_at,
        subtotal_minor=order.subtotal_minor,
        discount_minor=order.discount_minor,
        discount_reason=order.discount_reason,
        total_minor=order.total_minor,
        paid_minor=paid,
        outstanding_minor=order.outstanding_minor,
        cancel_reason=order.cancel_reason,
        note=order.note,
        item_count=sum(1 for i in order.items if i.status == ITEM_ACTIVE),
        items=items,
        payments=payments,
    )


def open_order(session: Session, table_id: int) -> Order:
    """Open an order on a free table (idempotent while one is active)."""
    table = tenant.get_scoped(session, CafeTable, table_id, "Стол")
    if not table.is_active:
        raise ValidationError("Стол неактивен")
    existing = session.scalar(
        tenant.scoped(
            session,
            _order_query().where(
                Order.table_id == table_id, Order.status.in_(ACTIVE_ORDER_STATUSES)
            ),
            Order,
        )
    )
    if existing is not None:
        return existing
    shift = cash_service.require_open_shift(session)
    now = _now()
    order = Order(
        cafe_id=table.cafe_id,
        uuid=str(uuid.uuid4()),
        table_id=table_id,
        status=ORDER_OPEN,
        shift_id=shift.id,
        opened_at=now,
        subtotal_minor=0,
        discount_minor=0,
        total_minor=0,
        outstanding_minor=0,
        created_at=now,
    )
    session.add(order)
    session.flush()
    return order


def active_order_for_table(session: Session, table_id: int) -> Order | None:
    tenant.get_scoped(session, CafeTable, table_id, "Стол")
    return session.scalar(
        tenant.scoped(
            session,
            _order_query().where(
                Order.table_id == table_id, Order.status.in_(ACTIVE_ORDER_STATUSES)
            ),
            Order,
        )
    )


def list_orders(session: Session, *, status: str = "active", limit: int = 50) -> list[OrderOut]:
    stmt = tenant.scoped(
        session, _order_query().order_by(Order.id.desc()), Order
    ).limit(limit)
    if status == "active":
        stmt = stmt.where(Order.status.in_(ACTIVE_ORDER_STATUSES))
    elif status != "all":
        stmt = stmt.where(Order.status == status)
    # `_order_query` eager-loads collection relationships, so SQLAlchemy emits
    # one row per payment/refund; unique() collapses them before iteration.
    return [order_out(session, o) for o in session.scalars(stmt).unique()]


def _require_open_for_edit(order: Order) -> None:
    if order.status != ORDER_OPEN:
        raise ConflictError(
            ORDER_NOT_PAYABLE,
            "Заказ недоступен для редактирования — верните его с оплаты",
        )


def add_item(session: Session, order_id: int, data: OrderItemIn) -> Order:
    order = get_order(session, order_id)
    _require_open_for_edit(order)
    product = catalog_service.get_product(session, data.product_id)
    if not product.is_available:
        raise ValidationError(f"«{product.name}» не продаётся")
    price = product.selling_price_minor
    existing = next(
        (
            i
            for i in order.items
            if i.status == ITEM_ACTIVE
            and i.product_id == product.id
            and i.unit_price_minor == price
        ),
        None,
    )
    if existing is not None:
        existing.qty_milli += data.qty_milli
        existing.line_total_minor = line_total(existing.unit_price_minor, existing.qty_milli)
    else:
        order.items.append(
            OrderItem(
                cafe_id=order.cafe_id,
                product_id=product.id,
                name_snapshot=product.name,
                unit_price_minor=price,
                qty_milli=data.qty_milli,
                line_total_minor=line_total(price, data.qty_milli),
                unit_cost_minor=0,
                cost_source="none",
                status=ITEM_ACTIVE,
                note=data.note,
                created_at=_now(),
            )
        )
    _recalc(order)
    session.flush()
    return order


def _find_item(order: Order, item_id: int) -> OrderItem:
    item = next((i for i in order.items if i.id == item_id), None)
    if item is None:
        raise NotFoundError("Позиция заказа")
    return item


def set_item_qty(session: Session, order_id: int, item_id: int, data: OrderQtyIn) -> Order:
    order = get_order(session, order_id)
    _require_open_for_edit(order)
    item = _find_item(order, item_id)
    if item.status != ITEM_ACTIVE:
        raise ConflictError("ITEM_VOIDED", "Отменённую позицию изменить нельзя")
    item.qty_milli = data.qty_milli
    item.line_total_minor = line_total(item.unit_price_minor, item.qty_milli)
    _recalc(order)
    session.flush()
    return order


def void_item(session: Session, order_id: int, item_id: int, reason: str) -> Order:
    order = get_order(session, order_id)
    _require_open_for_edit(order)
    item = _find_item(order, item_id)
    item.status = ITEM_VOIDED
    item.void_reason = reason
    _recalc(order)
    session.flush()
    return order


def restore_item(session: Session, order_id: int, item_id: int) -> Order:
    order = get_order(session, order_id)
    _require_open_for_edit(order)
    item = _find_item(order, item_id)
    item.status = ITEM_ACTIVE
    item.void_reason = None
    _recalc(order)
    session.flush()
    return order


def set_discount(session: Session, order_id: int, data: DiscountIn) -> Order:
    order = get_order(session, order_id)
    _require_open_for_edit(order)

    # C-06: the discount PIN is enforced here, not only in the UI.
    pos_settings = settings_service.get_section(session, "pos")
    pin_hash = pos_settings.get("pin_hash")
    if pos_settings.get("discount_pin_enabled") and pin_hash:
        if not data.pin:
            raise DomainError(
                DISCOUNT_PIN_REQUIRED,
                "Для скидки требуется PIN-код",
                status=403,
            )
        if not verify_pin(data.pin, str(pin_hash)):
            raise DomainError(
                INVALID_DISCOUNT_PIN,
                "Неверный PIN-код скидки",
                status=403,
            )
    subtotal = sum(i.line_total_minor for i in order.items if i.status == ITEM_ACTIVE)
    if data.amount_minor > subtotal:
        raise ValidationError(
            "Скидка не может превышать сумму заказа",
            [{"field": "amount_minor", "message": "скидка больше итоговой суммы"}],
        )
    order.discount_minor = data.amount_minor
    order.discount_reason = data.reason or "Chegirma"
    _recalc(order)
    session.flush()
    return order


def clear_discount(session: Session, order_id: int) -> Order:
    order = get_order(session, order_id)
    _require_open_for_edit(order)
    order.discount_minor = 0
    order.discount_reason = None
    _recalc(order)
    session.flush()
    return order


def request_bill(session: Session, order_id: int) -> Order:
    order = get_order(session, order_id)
    if order.status == ORDER_AWAITING:
        return order
    if order.status != ORDER_OPEN:
        raise ConflictError(ORDER_NOT_PAYABLE, "Для этого заказа счёт не запрашивается")
    if not any(i.status == ITEM_ACTIVE for i in order.items):
        raise ValidationError("Для пустого заказа счёт не запрашивается")
    order.status = ORDER_AWAITING
    session.flush()
    return order


def resume_order(session: Session, order_id: int) -> Order:
    order = get_order(session, order_id)
    if order.status == ORDER_AWAITING:
        order.status = ORDER_OPEN
        session.flush()
    elif order.status != ORDER_OPEN:
        raise ConflictError(ORDER_NOT_PAYABLE, "Заказ уже закрыт")
    return order


def cancel_order(session: Session, order_id: int, reason: str) -> Order:
    order = get_order(session, order_id)
    if order.status not in ACTIVE_ORDER_STATUSES:
        raise ConflictError(ORDER_NOT_PAYABLE, "Отменить можно только открытый заказ")
    if order.payments:
        raise ConflictError(
            "ORDER_HAS_PAYMENTS",
            "Нельзя отменить оплаченный заказ — оформите возврат",
        )
    order.status = ORDER_CANCELLED
    order.cancel_reason = reason
    order.closed_at = _now()
    session.flush()
    return order


# ---------------- payment & receipt ----------------


def _finalize_stock(session: Session, order: Order, now: str, actor: str) -> None:
    """S3/S4: consume stock once, at close, with the cost snapshot."""
    allow_negative = bool(settings_service.get_section(session, "pos").get("allow_negative_stock", False))
    plan: list[tuple[Product, int, int, OrderItem]] = []

    for item in order.items:
        if item.status != ITEM_ACTIVE:
            continue
        product = (
            session.get(Product, item.product_id)
            if item.product_id is not None
            else None
        )
        if product is None or product.cafe_id != order.cafe_id:
            item.unit_cost_minor = 0
            item.cost_source = "none"
            continue
        if product.stock_mode == STOCK_SIMPLE:
            level = session.get(StockLevel, product.id)
            cost = level.avg_cost_minor if level else product.cost_price_minor
            item.unit_cost_minor = cost
            item.cost_source = "simple"
            plan.append((product, -item.qty_milli, cost, item))
        elif product.stock_mode == STOCK_RECIPE:
            recipe_items = list(
                session.scalars(
                    select(RecipeItem).where(
                        RecipeItem.product_id == product.id,
                        RecipeItem.cafe_id == order.cafe_id,
                    )
                )
            )
            item.unit_cost_minor = catalog_service.recipe_cost_minor(session, recipe_items)
            item.cost_source = "recipe"
            for ri in recipe_items:
                ingredient = session.get(Product, ri.ingredient_id)
                if ingredient is None or ingredient.cafe_id != order.cafe_id:
                    continue
                used = from_decimal(qty_units(ri.qty_milli) * qty_units(item.qty_milli))
                level = session.get(StockLevel, ri.ingredient_id)
                cost = level.avg_cost_minor if level else ingredient.cost_price_minor
                plan.append((ingredient, -used, cost, item))
        else:
            # Non-inventoried item: still snapshot the manually entered cost so
            # COGS and profit are real instead of 0 (BUSINESS_RULES §7).
            item.unit_cost_minor = product.cost_price_minor
            item.cost_source = "product"

    if not allow_negative and plan:
        required: dict[int, int] = defaultdict(int)
        for product, delta, _cost, _item in plan:
            required[product.id] += delta
        shortages = []
        for product_id, delta in required.items():
            level = session.get(StockLevel, product_id)
            available = level.qty_milli if level else 0
            if available + delta < 0:
                product = session.get(Product, product_id)
                shortages.append(product.name if product else str(product_id))
        if shortages:
            raise ConflictError(
                NEGATIVE_STOCK,
                "Недостаточно запасов: " + ", ".join(sorted(shortages)),
            )

    for product, delta, cost, item in plan:
        level = session.get(StockLevel, product.id)
        if level is None:
            level = StockLevel(
                cafe_id=order.cafe_id,
                product_id=product.id,
                qty_milli=0,
                avg_cost_minor=cost,
                updated_at=now,
            )
            session.add(level)
        level.qty_milli += delta
        level.updated_at = now
        session.add(
            StockMovement(
                cafe_id=order.cafe_id,
                product_id=product.id,
                type=MOVE_S_SALE if product.stock_mode == STOCK_SIMPLE else MOVE_S_CONSUMPTION,
                qty_delta_milli=delta,
                unit_cost_minor=cost,
                order_id=order.id,
                order_item_id=item.id,
                created_at=now,
                created_by=actor,
            )
        )


def _ensure_payment_matches(payment: Payment, order_id: int, data: PaymentIn) -> None:
    """A reused UUID must describe exactly the same payment (C-02)."""
    if (
        payment.order_id != order_id
        or payment.method_id != data.method_id
        or payment.amount_minor != data.amount_minor
    ):
        raise ConflictError(
            IDEMPOTENCY_CONFLICT,
            "Этот идентификатор запроса уже использован для другого платежа",
        )


def _outstanding_from_ledger(session: Session, order: Order) -> int:
    """Recompute the balance from the ledger, ignoring any cached value."""
    paid = session.scalar(
        select(func.coalesce(func.sum(Payment.amount_minor), 0)).where(
            Payment.order_id == order.id
        )
    )
    refunded = session.scalar(
        select(func.coalesce(func.sum(Refund.total_minor), 0)).where(
            Refund.order_id == order.id
        )
    )
    return max(0, order.total_minor - (int(paid or 0) - int(refunded or 0)))


def _insert_payment(session: Session, values: dict) -> bool:
    """Insert a payment; return True only when a new row was created.

    The caller already holds the order row lock, so same-order duplicates are
    handled before this point. The unique UUID index remains the final
    backstop for the same UUID being used on two different orders at once.
    """
    dialect = session.get_bind().dialect.name
    if dialect == "sqlite":
        statement = (
            sqlite_insert(Payment)
            .values(**values)
            .on_conflict_do_nothing(index_elements=["uuid"])
        )
        return session.execute(statement).rowcount != 0
    if dialect == "postgresql":
        statement = (
            postgres_insert(Payment)
            .values(**values)
            .on_conflict_do_nothing(index_elements=["uuid"])
        )
        return session.execute(statement).rowcount != 0
    session.add(Payment(**values))
    session.flush()
    return True


def pay(
    session: Session,
    order_id: int,
    data: PaymentIn,
    actor: str = "cashier",
) -> tuple[Order, Payment, ReceiptOut, bool, bool]:
    """Record a payment atomically.

    Returns `(order, payment, receipt, fully_paid, created)`. `created` is
    False for an idempotent replay so the caller does not audit a second
    financial event (V-12).
    """
    order = get_order(session, order_id)

    # C-02: a retry with the same client UUID returns the original result and
    # never creates a second payment, cash movement or receipt number.
    existing = session.scalar(select(Payment).where(Payment.uuid == data.uuid))
    if existing is not None:
        _ensure_payment_matches(existing, order.id, data)
        session.refresh(order)
        return (
            order,
            existing,
            build_receipt(session, existing),
            order.outstanding_minor == 0,
            False,
        )

    if order.status not in ACTIVE_ORDER_STATUSES:
        raise ConflictError(ORDER_NOT_PAYABLE, "Заказ не готов к оплате")
    if order.outstanding_minor <= 0:
        raise ConflictError(ORDER_NOT_PAYABLE, "Заказ полностью оплачен")
    if data.amount_minor > order.outstanding_minor:
        raise ConflictError(
            OUTSTANDING_EXCEEDED,
            f"Сумма платежа не может превышать остаток ({order.outstanding_minor / 100:.2f})",
        )

    method = session.get(PaymentMethod, data.method_id)
    if method is None or method.cafe_id != order.cafe_id or not method.is_enabled:
        raise ValidationError("Способ оплаты не найден или отключён")

    # C-03: the server computes cash change. `received_minor` is the cash
    # tendered; any client-supplied change value is ignored.
    if method.kind == PAYMENT_METHOD_CASH:
        received = data.received_minor if data.received_minor is not None else data.amount_minor
        if received < data.amount_minor:
            raise ValidationError(
                "Полученная сумма не может быть меньше суммы платежа",
                [{"field": "received_minor", "message": "меньше суммы платежа"}],
            )
        change = received - data.amount_minor
    else:
        if data.received_minor is not None and data.received_minor != data.amount_minor:
            raise ValidationError(
                "При безналичной оплате сдача не выдаётся",
                [{"field": "received_minor", "message": "сдача запрещена"}],
            )
        change = 0

    shift = session.get(CashShift, order.shift_id)
    if shift is None or shift.cafe_id != order.cafe_id or shift.status != SHIFT_OPEN:
        raise ConflictError("SHIFT_CLOSED", "Смена закрыта — приём оплаты невозможен")

    # V-10: the conditional UPDATE is the serialization point.
    #
    # SQLite has a single writer: this statement takes the write lock and the
    # next writer waits, then re-evaluates the predicate against the committed
    # row. PostgreSQL locks the order row and, under READ COMMITTED, re-checks
    # the WHERE clause after waiting. In both engines only one concurrent
    # request can reserve the same outstanding balance.
    reserved = session.execute(
        update(Order)
        .where(
            Order.id == order.id,
            Order.status.in_(ACTIVE_ORDER_STATUSES),
            Order.outstanding_minor >= data.amount_minor,
        )
        .values(outstanding_minor=Order.outstanding_minor - data.amount_minor)
    )
    if reserved.rowcount == 0:
        # The balance or status changed under us. A same-UUID replay may have
        # won the race; return its stored result instead of a spurious 409.
        # One request is one transaction (get_session) and nothing has been
        # written yet, so discarding it here is safe and releases the lock.
        session.rollback()
        session.refresh(order)
        existing = session.scalar(select(Payment).where(Payment.uuid == data.uuid))
        if existing is not None:
            _ensure_payment_matches(existing, order.id, data)
            return (
                order,
                existing,
                build_receipt(session, existing),
                order.outstanding_minor == 0,
                False,
            )
        if order.status not in ACTIVE_ORDER_STATUSES:
            raise ConflictError(ORDER_NOT_PAYABLE, "Заказ не готов к оплате")
        raise ConflictError(
            OUTSTANDING_EXCEEDED,
            f"Сумма платежа не может превышать остаток ({order.outstanding_minor / 100:.2f})",
        )

    # We now own the order row. A concurrent same-UUID request may have
    # committed while we waited for the lock: undo our reservation and return
    # the original payment.
    existing = session.scalar(select(Payment).where(Payment.uuid == data.uuid))
    if existing is not None:
        session.rollback()
        order = get_order(session, order_id)
        payment = session.scalar(select(Payment).where(Payment.uuid == data.uuid))
        if payment is None:  # pragma: no cover - row existed before rollback
            raise ConflictError(IDEMPOTENCY_CONFLICT, "Не удалось сохранить платёж")
        _ensure_payment_matches(payment, order.id, data)
        session.refresh(order)
        return (
            order,
            payment,
            build_receipt(session, payment),
            order.outstanding_minor == 0,
            False,
        )

    # Re-read the order and the ledger inside the protected section. The
    # cached `outstanding_minor` is a guard; the ledger is authoritative.
    session.refresh(order)
    if order.status not in ACTIVE_ORDER_STATUSES:
        raise ConflictError(ORDER_NOT_PAYABLE, "Заказ не готов к оплате")
    ledger_outstanding = _outstanding_from_ledger(session, order)
    if data.amount_minor > ledger_outstanding:
        raise ConflictError(
            OUTSTANDING_EXCEEDED,
            f"Сумма платежа не может превышать остаток ({ledger_outstanding / 100:.2f})",
        )

    # V-06: allocate the receipt only after the reservation and the same-UUID
    # re-check. A losing replay never reaches this line, and if the insert or
    # ledger write fails the whole transaction (including the counter) rolls
    # back.
    now = _now()
    receipt_number = counters.next_value(session, "receipt")
    created = _insert_payment(
        session,
        {
            "cafe_id": order.cafe_id,
            "uuid": data.uuid,
            "order_id": order.id,
            "method_id": method.id,
            "amount_minor": data.amount_minor,
            "change_minor": change,
            "receipt_number": receipt_number,
            "shift_id": shift.id,
            "business_date": shift.business_date,
            "created_at": now,
            "created_by": actor,
        },
    )
    payment = session.scalar(select(Payment).where(Payment.uuid == data.uuid))
    if payment is None:  # pragma: no cover - insert or conflict always yields a row
        raise ConflictError(IDEMPOTENCY_CONFLICT, "Не удалось сохранить платёж")
    if not created:
        # The UUID was used concurrently on a different order (the unique
        # index is global). A matching payment on this order was already
        # handled above; undo the reservation before returning or raising.
        session.rollback()
        order = get_order(session, order_id)
        payment = session.scalar(select(Payment).where(Payment.uuid == data.uuid))
        if payment is None:  # pragma: no cover
            raise ConflictError(IDEMPOTENCY_CONFLICT, "Не удалось сохранить платёж")
        _ensure_payment_matches(payment, order.id, data)
        session.refresh(order)
        return (
            order,
            payment,
            build_receipt(session, payment),
            order.outstanding_minor == 0,
            False,
        )

    session.flush()

    session.add(
        CashMovement(
            cafe_id=order.cafe_id,
            shift_id=shift.id,
            type=MOVE_PAYMENT,
            amount_minor=data.amount_minor,
            payment_id=payment.id,
            created_at=now,
            created_by=actor,
        )
    )
    if change:
        session.add(
            CashMovement(
                cafe_id=order.cafe_id,
                shift_id=shift.id,
                type=MOVE_CHANGE,
                amount_minor=-change,
                payment_id=payment.id,
                created_at=now,
                created_by=actor,
            )
        )

    # Reload the collections so the totals include payments committed by
    # concurrent requests; the in-memory order was loaded before the lock.
    session.refresh(order, ["payments", "items", "refunds"])
    _recalc(order)
    fully_paid = order.outstanding_minor == 0
    if fully_paid:
        _finalize_stock(session, order, now, actor)
        order.status = ORDER_PAID
        order.closed_at = now
    session.flush()
    return order, payment, build_receipt(session, payment), fully_paid, True


def build_receipt(session: Session, payment: Payment) -> ReceiptOut:
    order = session.scalar(
        tenant.scoped(
            session, _order_query().where(Order.id == payment.order_id), Order
        )
    )
    if order is None:  # pragma: no cover - payment always references an order
        raise NotFoundError("Заказ")
    method = payment.method or session.get(PaymentMethod, payment.method_id)
    cafe = settings_service.get_section(session, "cafe")
    table = tenant.get_scoped_or_none(session, CafeTable, order.table_id)
    return ReceiptOut(
        receipt_number=payment.receipt_number,
        business_date=payment.business_date,
        created_at=payment.created_at,
        order_id=order.id,
        table_number=table.number if table else None,
        cafe_name=str(cafe.get("name") or "Кафе"),
        cafe_address=str(cafe.get("address") or ""),
        cafe_phone=str(cafe.get("phone") or ""),
        cashier="Kassir",
        items=[
            ReceiptLineOut(
                name=i.name_snapshot,
                qty_milli=i.qty_milli,
                unit_price_minor=i.unit_price_minor,
                line_total_minor=i.line_total_minor,
            )
            for i in order.items
            if i.status == ITEM_ACTIVE
        ],
        subtotal_minor=order.subtotal_minor,
        discount_minor=order.discount_minor,
        total_minor=order.total_minor,
        payments=[
            ReceiptPaymentOut(
                method_name=(p.method.name if p.method else (method.name if method else "—")),
                amount_minor=p.amount_minor,
                change_minor=p.change_minor,
            )
            for p in order.payments
        ],
        change_minor=payment.change_minor,
    )


def receipt_by_number(session: Session, receipt_number: int) -> ReceiptOut:
    payment = session.scalar(
        select(Payment)
        .options(joinedload(Payment.method))
        .where(
            Payment.receipt_number == receipt_number,
            Payment.cafe_id == tenant.cafe_id(session),
        )
    )
    if payment is None:
        raise NotFoundError("Чек")
    return build_receipt(session, payment)


def latest_receipt(session: Session) -> ReceiptOut | None:
    payment = session.scalar(
        tenant.scoped(
            session,
            select(Payment).options(joinedload(Payment.method)).order_by(Payment.id.desc()),
            Payment,
        ).limit(1)
    )
    return build_receipt(session, payment) if payment else None
