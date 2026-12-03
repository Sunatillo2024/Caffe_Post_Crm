"""Read-only financial summaries (BUSINESS_RULES §7 formulas).

Every figure is derived from the ledger tables — payments, refunds, order item
cost snapshots and expenses — never from cached UI state.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core import tenant
from app.core.money import from_decimal, qty_units, to_decimal
from app.core.time import today_business_date
from app.models.cash import (
    MOVE_ADJ_IN,
    MOVE_ADJ_OUT,
    MOVE_EXPENSE,
    MOVE_OPENING,
    MOVE_PAYMENT,
    MOVE_REFUND,
    CashMovement,
    CashShift,
)
from app.models.catalog import STOCK_SIMPLE, Product
from app.models.expenses import Expense
from app.models.orders import ORDER_PAID, Order, OrderItem
from app.models.payments import Payment, PaymentMethod, Refund
from app.models.stock import StockLevel, StockMovement
from app.models.tables import CafeTable
from app.schemas.schemas import (
    ActiveOrderRowOut,
    CashReportRowOut,
    DailyTotals,
    DashboardOut,
    LowStockRowOut,
    PaymentMethodTotalOut,
    ProductStatOut,
    RecentPaymentRowOut,
    ReportSummaryOut,
    StockFlowRowOut,
)
from app.services import cash_service


def _d(value: date | str) -> str:
    return value.isoformat() if isinstance(value, date) else value


def gross_sales(session: Session, business_date: date | str) -> int:
    return int(
        session.scalar(
            select(func.coalesce(func.sum(Payment.amount_minor), 0)).where(
                Payment.business_date == _d(business_date),
                Payment.cafe_id == tenant.cafe_id(session),
            )
        )
        or 0
    )


def refunds_total(session: Session, business_date: date | str) -> int:
    day = _d(business_date)
    return int(
        session.scalar(
            select(func.coalesce(func.sum(Refund.total_minor), 0)).where(
                func.substr(Refund.created_at, 1, 10) == day,
                Refund.cafe_id == tenant.cafe_id(session),
            )
        )
        or 0
    )


def discounts_total(session: Session, business_date: date | str) -> int:
    return int(
        session.scalar(
            select(func.coalesce(func.sum(Order.discount_minor), 0))
            .join(CashShift, Order.shift_id == CashShift.id)
            .where(
                CashShift.business_date == _d(business_date),
                Order.status == ORDER_PAID,
                Order.cafe_id == tenant.cafe_id(session),
            )
        )
        or 0
    )


def expenses_total(session: Session, date_from: str, date_to: str) -> int:
    return int(
        session.scalar(
            select(func.coalesce(func.sum(Expense.amount_minor), 0)).where(
                func.substr(Expense.paid_at, 1, 10) >= date_from,
                func.substr(Expense.paid_at, 1, 10) <= date_to,
                Expense.reversed_of.is_(None),
                Expense.cafe_id == tenant.cafe_id(session),
            )
        )
        or 0
    )


def daily_totals(session: Session, business_date: date | str) -> DailyTotals:
    day = _d(business_date)
    gross = gross_sales(session, day)
    refunds = refunds_total(session, day)
    return DailyTotals(
        business_date=date.fromisoformat(day),
        gross_sales_minor=gross,
        discounts_minor=discounts_total(session, day),
        refunds_minor=refunds,
        net_sales_minor=gross - refunds,
    )


# ---------------- ranged reports ----------------


def _paid_items(session: Session, date_from: str, date_to: str) -> list[OrderItem]:
    return list(
        session.scalars(
            select(OrderItem)
            .join(Order, OrderItem.order_id == Order.id)
            .join(CashShift, Order.shift_id == CashShift.id)
            .where(
                CashShift.business_date >= date_from,
                CashShift.business_date <= date_to,
                Order.status == ORDER_PAID,
                Order.cafe_id == tenant.cafe_id(session),
                OrderItem.status == "active",
            )
        )
    )


def cogs_for_items(items: list[OrderItem]) -> int:
    total = 0
    for item in items:
        total += from_decimal(qty_units(item.qty_milli) * to_decimal(item.unit_cost_minor))
    return total


def summary(session: Session, date_from: str, date_to: str) -> ReportSummaryOut:
    gross = int(
        session.scalar(
            select(func.coalesce(func.sum(Payment.amount_minor), 0)).where(
                Payment.business_date >= date_from,
                Payment.business_date <= date_to,
                Payment.cafe_id == tenant.cafe_id(session),
            )
        )
        or 0
    )
    refunds = int(
        session.scalar(
            select(func.coalesce(func.sum(Refund.total_minor), 0)).where(
                func.substr(Refund.created_at, 1, 10) >= date_from,
                func.substr(Refund.created_at, 1, 10) <= date_to,
                Refund.cafe_id == tenant.cafe_id(session),
            )
        )
        or 0
    )
    discounts = int(
        session.scalar(
            select(func.coalesce(func.sum(Order.discount_minor), 0))
            .join(CashShift, Order.shift_id == CashShift.id)
            .where(
                CashShift.business_date >= date_from,
                CashShift.business_date <= date_to,
                Order.status == ORDER_PAID,
                Order.cafe_id == tenant.cafe_id(session),
            )
        )
        or 0
    )
    counts = session.execute(
        select(
            func.count(Payment.id),
            func.count(func.distinct(Payment.order_id)),
        ).where(
            Payment.business_date >= date_from,
            Payment.business_date <= date_to,
            Payment.cafe_id == tenant.cafe_id(session),
        )
    ).one()
    receipts_count, _paid_orders = int(counts[0] or 0), int(counts[1] or 0)
    orders_count = int(
        session.scalar(
            select(func.count(Order.id))
            .join(CashShift, Order.shift_id == CashShift.id)
            .where(
                CashShift.business_date >= date_from,
                CashShift.business_date <= date_to,
                Order.cafe_id == tenant.cafe_id(session),
            )
        )
        or 0
    )
    by_method_rows = session.execute(
        select(
            PaymentMethod.id,
            PaymentMethod.name,
            PaymentMethod.kind,
            func.coalesce(func.sum(Payment.amount_minor), 0),
            func.count(Payment.id),
        )
        .join(Payment, Payment.method_id == PaymentMethod.id)
        .where(
            Payment.business_date >= date_from,
            Payment.business_date <= date_to,
            Payment.cafe_id == tenant.cafe_id(session),
        )
        .group_by(PaymentMethod.id)
        .order_by(PaymentMethod.sort)
    ).all()
    cogs = cogs_for_items(_paid_items(session, date_from, date_to))
    expenses = expenses_total(session, date_from, date_to)
    net_sales = gross - refunds
    gross_profit = net_sales - cogs
    return ReportSummaryOut(
        date_from=date_from,
        date_to=date_to,
        gross_sales_minor=gross,
        discounts_minor=discounts,
        refunds_minor=refunds,
        net_sales_minor=net_sales,
        cogs_minor=cogs,
        gross_profit_minor=gross_profit,
        expenses_minor=expenses,
        net_profit_minor=gross_profit - expenses,
        orders_count=orders_count,
        receipts_count=receipts_count,
        payments_by_method=[
            PaymentMethodTotalOut(
                method_id=int(r[0]),
                method_name=str(r[1]),
                kind=str(r[2]),
                amount_minor=int(r[3] or 0),
                count=int(r[4] or 0),
            )
            for r in by_method_rows
        ],
    )


def product_stats(session: Session, date_from: str, date_to: str) -> list[ProductStatOut]:
    items = _paid_items(session, date_from, date_to)
    grouped: dict[str, dict] = {}
    for item in items:
        key = item.name_snapshot
        row = grouped.setdefault(
            key,
            {
                "product_id": item.product_id,
                "name": key,
                "qty_milli": 0,
                "revenue_minor": 0,
                "cogs_minor": 0,
            },
        )
        row["qty_milli"] += item.qty_milli
        row["revenue_minor"] += item.line_total_minor
        row["cogs_minor"] += from_decimal(
            qty_units(item.qty_milli) * to_decimal(item.unit_cost_minor)
        )
    out = [
        ProductStatOut(
            product_id=row["product_id"],
            name=row["name"],
            qty_milli=row["qty_milli"],
            revenue_minor=row["revenue_minor"],
            cogs_minor=row["cogs_minor"],
            profit_minor=row["revenue_minor"] - row["cogs_minor"],
        )
        for row in grouped.values()
    ]
    out.sort(key=lambda r: r.revenue_minor, reverse=True)
    return out


def inventory_flow(session: Session, date_from: str, date_to: str) -> list[StockFlowRowOut]:
    """Stock received and issued per product for the period (S1/S3 ledger)."""
    movements = session.scalars(
        select(StockMovement).where(
            StockMovement.cafe_id == tenant.cafe_id(session),
            func.substr(StockMovement.created_at, 1, 10) >= date_from,
            func.substr(StockMovement.created_at, 1, 10) <= date_to,
        )
    )
    received: dict[int, int] = defaultdict(int)
    issued: dict[int, int] = defaultdict(int)
    for move in movements:
        if move.qty_delta_milli >= 0:
            received[move.product_id] += move.qty_delta_milli
        else:
            issued[move.product_id] -= move.qty_delta_milli

    products = {
        p.id: p for p in session.scalars(tenant.scoped(session, select(Product), Product))
    }
    levels = {
        l.product_id: l
        for l in session.scalars(tenant.scoped(session, select(StockLevel), StockLevel))
    }
    product_ids = {pid for pid in received | issued if pid in products}
    for product in products.values():
        level = levels.get(product.id)
        on_hand = level.qty_milli if level else 0
        if product.stock_mode == STOCK_SIMPLE and product.is_archived == 0 and on_hand:
            product_ids.add(product.id)

    rows = []
    for product_id in product_ids:
        product = products[product_id]
        level = levels.get(product_id)
        qty = level.qty_milli if level else 0
        avg = level.avg_cost_minor if level else product.cost_price_minor
        rows.append(
            StockFlowRowOut(
                product_id=product.id,
                name=product.name,
                unit=product.unit,
                stock_mode=product.stock_mode,
                received_milli=received.get(product_id, 0),
                issued_milli=issued.get(product_id, 0),
                balance_milli=qty,
                value_minor=from_decimal(qty_units(qty) * to_decimal(avg)),
            )
        )
    rows.sort(key=lambda row: row.name.lower())
    return rows


def cash_report(session: Session, date_from: str, date_to: str) -> list[CashReportRowOut]:
    shifts = list(
        session.scalars(
            select(CashShift)
            .where(
                CashShift.business_date >= date_from,
                CashShift.business_date <= date_to,
                CashShift.cafe_id == tenant.cafe_id(session),
            )
            .order_by(CashShift.business_date.desc(), CashShift.id.desc())
        )
    )
    rows: list[CashReportRowOut] = []
    for shift in shifts:
        movements = list(
            session.scalars(
                select(CashMovement).where(
                    CashMovement.shift_id == shift.id,
                    CashMovement.cafe_id == shift.cafe_id,
                )
            )
        )
        by_type: dict[str, int] = {}
        for move in movements:
            by_type[move.type] = by_type.get(move.type, 0) + move.amount_minor
        payments_count = int(
            session.scalar(
                select(func.count(Payment.id)).where(
                    Payment.shift_id == shift.id,
                    Payment.cafe_id == shift.cafe_id,
                )
            )
            or 0
        )
        rows.append(
            CashReportRowOut(
                shift_id=shift.id,
                business_date=shift.business_date,
                status=shift.status,
                opened_at=shift.opened_at,
                closed_at=shift.closed_at,
                opening_minor=by_type.get(MOVE_OPENING, shift.opening_balance_minor),
                payments_in_minor=by_type.get(MOVE_PAYMENT, 0),
                refunds_out_minor=abs(by_type.get(MOVE_REFUND, 0)),
                expenses_out_minor=abs(by_type.get(MOVE_EXPENSE, 0)),
                adjustments_minor=by_type.get(MOVE_ADJ_IN, 0) + by_type.get(MOVE_ADJ_OUT, 0),
                expected_minor=cash_service.expected_balance(session, shift),
                counted_minor=shift.counted_closing_minor,
                difference_minor=shift.difference_minor,
                payments_count=payments_count,
            )
        )
    return rows


# ---------------- dashboard ----------------


def dashboard(session: Session) -> DashboardOut:
    day = today_business_date().isoformat()
    today = daily_totals(session, day)
    orders_today = int(
        session.scalar(
            select(func.count(Order.id))
            .join(CashShift, Order.shift_id == CashShift.id)
            .where(
                CashShift.business_date == day,
                Order.cafe_id == tenant.cafe_id(session),
            )
        )
        or 0
    )
    cogs = cogs_for_items(_paid_items(session, day, day))
    expenses = expenses_total(session, day, day)
    gross_profit = today.net_sales_minor - cogs

    active_orders = list(
        session.scalars(
            select(Order)
            .options(joinedload(Order.items))
            .where(
                Order.status.in_(("open", "awaiting_payment")),
                Order.cafe_id == tenant.cafe_id(session),
            )
            .order_by(Order.id.desc())
        ).unique()
    )
    tables = {
        t.id: t
        for t in session.scalars(
            tenant.scoped(session, select(CafeTable), CafeTable)
        )
    }
    active_rows = [
        ActiveOrderRowOut(
            id=o.id,
            table_id=o.table_id,
            table_number=tables[o.table_id].number if o.table_id in tables else None,
            status=o.status,
            opened_at=o.opened_at,
            item_count=sum(1 for i in o.items if i.status == "active"),
            total_minor=o.total_minor,
            outstanding_minor=o.outstanding_minor,
        )
        for o in active_orders
    ]

    payment_rows = session.execute(
        select(Payment, PaymentMethod, Order.table_id)
        .join(PaymentMethod, Payment.method_id == PaymentMethod.id)
        .join(Order, Payment.order_id == Order.id)
        .where(
            Payment.business_date == day,
            Payment.cafe_id == tenant.cafe_id(session),
        )
        .order_by(Payment.id.desc())
        .limit(8)
    ).all()
    recent_payments = [
        RecentPaymentRowOut(
            id=payment.id,
            receipt_number=payment.receipt_number,
            table_number=tables[table_id].number if table_id in tables else None,
            method_name=method.name,
            amount_minor=payment.amount_minor,
            created_at=payment.created_at,
        )
        for payment, method, table_id in payment_rows
    ]

    low_stock = []
    levels = {
        l.product_id: l
        for l in session.scalars(tenant.scoped(session, select(StockLevel), StockLevel))
    }
    for product in session.scalars(
        tenant.scoped(
            session,
            select(Product).where(
                Product.stock_mode == STOCK_SIMPLE, Product.is_archived == 0
            ),
            Product,
        )
    ):
        if product.min_stock_milli is None:
            continue
        level = levels.get(product.id)
        qty = level.qty_milli if level else 0
        if qty < product.min_stock_milli:
            low_stock.append(
                LowStockRowOut(
                    product_id=product.id,
                    name=product.name,
                    unit=product.unit,
                    qty_milli=qty,
                    min_stock_milli=product.min_stock_milli,
                )
            )

    shift = cash_service.get_open_shift(session)
    movements = []
    expected = 0
    if shift is not None:
        movements = list(
            session.scalars(
                select(CashMovement)
                .where(
                    CashMovement.shift_id == shift.id,
                    CashMovement.cafe_id == shift.cafe_id,
                )
                .order_by(CashMovement.id.desc())
                .limit(10)
            )
        )
        expected = cash_service.expected_balance(session, shift)

    return DashboardOut(
        today=today,
        orders_today=orders_today,
        expenses_today_minor=expenses,
        gross_profit_minor=gross_profit,
        net_profit_minor=gross_profit - expenses,
        active_orders=active_rows,
        recent_payments=recent_payments,
        low_stock=low_stock,
        shift=cash_service.shift_out(shift) if shift else None,
        expected_balance_minor=expected,
        movements=movements,
    )
