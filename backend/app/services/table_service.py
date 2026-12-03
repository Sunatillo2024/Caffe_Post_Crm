"""Table service — cafe-scoped CRUD and derived status (BUSINESS_RULES §2)."""

from __future__ import annotations

from sqlalchemy import String, func, select
from sqlalchemy.orm import Session

from app.core import tenant
from app.core.errors import ConflictError
from app.models.orders import ACTIVE_ORDER_STATUSES, ORDER_CANCELLED, ORDER_PAID, Order, OrderItem
from app.models.tables import CafeTable
from app.schemas.schemas import (
    TABLE_AVAILABLE,
    TABLE_INACTIVE,
    TABLE_OCCUPIED,
    TABLE_PAYMENT_PENDING,
    OrderHistoryOut,
    OrderSummaryOut,
    TableCreate,
    TableOut,
    TableUpdate,
)


def _table_status(order: Order | None) -> str:
    if order is None:
        return TABLE_AVAILABLE
    if order.status == "awaiting_payment":
        return TABLE_PAYMENT_PENDING
    return TABLE_OCCUPIED


def _table_out(table: CafeTable, order: Order | None) -> TableOut:
    return TableOut(
        id=table.id,
        number=table.number,
        name=table.name,
        capacity=table.capacity,
        is_active=bool(table.is_active),
        status=TABLE_INACTIVE if not table.is_active else _table_status(order),
        active_order_id=order.id if order else None,
        active_order_amount_minor=order.total_minor if order else None,
        active_order_opened_at=order.opened_at if order else None,
        active_order_item_count=(
            sum(1 for i in order.items if i.status == "active") if order else 0
        ),
    )


def _active_orders(session: Session) -> dict[int, Order]:
    orders = session.scalars(
        tenant.scoped(
            session,
            select(Order).where(Order.status.in_(ACTIVE_ORDER_STATUSES)),
            Order,
        )
    )
    return {o.table_id: o for o in orders if o.table_id is not None}


def get_table(session: Session, table_id: int) -> TableOut:
    table = tenant.get_scoped(session, CafeTable, table_id, "Стол")
    order = session.scalar(
        tenant.scoped(
            session,
            select(Order).where(
                Order.table_id == table_id, Order.status.in_(ACTIVE_ORDER_STATUSES)
            ),
            Order,
        )
    )
    return _table_out(table, order)


def list_tables(
    session: Session, *, q: str | None = None, status: str | None = None
) -> list[TableOut]:
    stmt = tenant.scoped(session, select(CafeTable), CafeTable)
    if q:
        needle = q.strip()
        if needle:
            stmt = stmt.where(
                func.lower(CafeTable.name).contains(needle.lower())
                | (func.cast(CafeTable.number, String) == needle)
            )
    tables = list(session.scalars(stmt.order_by(CafeTable.sort, CafeTable.number)))
    active = _active_orders(session)
    rows = [_table_out(t, active.get(t.id)) for t in tables]
    if status:
        rows = [row for row in rows if row.status == status]
    return rows


def create_table(session: Session, data: TableCreate) -> CafeTable:
    cafe_id = tenant.cafe_id(session)
    dupe = session.scalar(
        select(CafeTable).where(
            CafeTable.cafe_id == cafe_id, CafeTable.number == data.number
        )
    )
    if dupe is not None:
        raise ConflictError("DUPLICATE_TABLE", "Стол с таким номером уже существует")
    sort = data.sort
    if sort is None:
        max_sort = session.scalar(
            select(func.coalesce(func.max(CafeTable.sort), 0)).where(
                CafeTable.cafe_id == cafe_id
            )
        )
        sort = int(max_sort or 0) + 1
    table = CafeTable(
        cafe_id=cafe_id,
        number=data.number,
        name=data.name or f"Стол {data.number}",
        capacity=data.capacity,
        is_active=1 if data.is_active else 0,
        sort=sort,
    )
    session.add(table)
    session.flush()
    return table


def update_table(session: Session, table_id: int, data: TableUpdate) -> CafeTable:
    t = tenant.get_scoped(session, CafeTable, table_id, "Стол")
    if data.number is not None and data.number != t.number:
        dupe = session.scalar(
            select(CafeTable).where(
                CafeTable.cafe_id == t.cafe_id,
                CafeTable.number == data.number,
                CafeTable.id != table_id,
            )
        )
        if dupe is not None:
            raise ConflictError("DUPLICATE_TABLE", "Стол с таким номером уже существует")
        t.number = data.number
    if data.name is not None:
        t.name = data.name
    if data.capacity is not None:
        t.capacity = data.capacity
    if data.is_active is not None:
        t.is_active = int(data.is_active)
    if data.sort is not None:
        t.sort = data.sort
    session.flush()
    return t


def delete_table(session: Session, table_id: int) -> None:
    """Deactivate a table; never delete history or an occupied table."""
    table = tenant.get_scoped(session, CafeTable, table_id, "Стол")
    active = session.scalar(
        tenant.scoped(
            session,
            select(Order).where(
                Order.table_id == table_id, Order.status.in_(ACTIVE_ORDER_STATUSES)
            ),
            Order,
        )
    )
    if active is not None:
        raise ConflictError(
            "TABLE_HAS_ACTIVE_ORDER",
            "Нельзя удалить стол с активным заказом — закройте или отмените заказ",
        )
    table.is_active = 0
    session.flush()


def table_order_history(
    session: Session, table_id: int, *, limit: int = 50, offset: int = 0
) -> OrderHistoryOut:
    """Closed order history for one table (paid + cancelled), newest first."""
    tenant.get_scoped(session, CafeTable, table_id, "Стол")
    conditions = (
        Order.cafe_id == tenant.cafe_id(session),
        Order.table_id == table_id,
        Order.status.in_((ORDER_PAID, ORDER_CANCELLED)),
    )
    total = int(session.scalar(select(func.count(Order.id)).where(*conditions)) or 0)
    orders = list(
        session.scalars(
            select(Order).where(*conditions).order_by(Order.id.desc()).limit(limit).offset(offset)
        )
    )
    item_counts: dict[int, int] = {}
    if orders:
        item_counts = dict(
            session.execute(
                select(OrderItem.order_id, func.count(OrderItem.id))
                .where(
                    OrderItem.order_id.in_([o.id for o in orders]),
                    OrderItem.status == "active",
                )
                .group_by(OrderItem.order_id)
            ).all()
        )
    items = [
        OrderSummaryOut(
            id=o.id,
            table_id=o.table_id,
            status=o.status,
            opened_at=o.opened_at,
            closed_at=o.closed_at,
            total_minor=o.total_minor,
            item_count=item_counts.get(o.id, 0),
        )
        for o in orders
    ]
    return OrderHistoryOut(items=items, total=total)
