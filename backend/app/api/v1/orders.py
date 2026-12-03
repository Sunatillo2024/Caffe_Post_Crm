"""Order, payment and receipt endpoints (API_CONTRACT §2.3–§2.4)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_cafe_owner, require_token
from app.core import tenant
from app.db.session import get_session
from app.models.auth import User
from app.models.payments import PaymentMethod
from app.schemas.schemas import (
    DiscountIn,
    OrderItemIn,
    OrderOut,
    OrderQtyIn,
    PaymentHistoryOut,
    PaymentIn,
    PaymentMethodOut,
    PaymentResultOut,
    ReasonIn,
    ReceiptOut,
    RefundIn,
    RefundOut,
)
from app.services import audit_service, order_service, print_service, refund_service

router = APIRouter(
    tags=["orders"],
    dependencies=[Depends(require_token), Depends(require_cafe_owner)],
)


@router.get("/payment-methods", response_model=list[PaymentMethodOut])
def payment_methods(session: Session = Depends(get_session)) -> list[PaymentMethod]:
    return list(
        session.scalars(
            tenant.scoped(
                session,
                select(PaymentMethod).where(PaymentMethod.is_enabled == 1),
                PaymentMethod,
            ).order_by(PaymentMethod.sort, PaymentMethod.id)
        )
    )


@router.post("/tables/{table_id}/orders", response_model=OrderOut, status_code=201)
def open_order(
    table_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> OrderOut:
    order = order_service.open_order(session, table_id)
    audit_service.record(
        session,
        "order.opened",
        entity_type="order",
        entity_id=order.id,
        payload={"table_id": table_id},
        actor=user.username,
    )
    session.flush()
    return order_service.order_out(session, order)


@router.get("/orders", response_model=list[OrderOut])
def list_orders(
    status: str = Query(default="active", pattern="^(active|paid|cancelled|all)$"),
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(get_session),
) -> list[OrderOut]:
    return order_service.list_orders(session, status=status, limit=limit)


@router.get("/orders/{order_id}", response_model=OrderOut)
def get_order(order_id: int, session: Session = Depends(get_session)) -> OrderOut:
    return order_service.order_out(session, order_service.get_order(session, order_id))


@router.post("/orders/{order_id}/items", response_model=OrderOut)
def add_item(
    order_id: int,
    data: OrderItemIn,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> OrderOut:
    order = order_service.add_item(session, order_id, data)
    audit_service.record(
        session,
        "order.item_added",
        entity_type="order",
        entity_id=order.id,
        payload=data.model_dump(mode="json"),
        actor=user.username,
    )
    session.flush()
    return order_service.order_out(session, order)


@router.patch("/orders/{order_id}/items/{item_id}", response_model=OrderOut)
def set_item_qty(
    order_id: int,
    item_id: int,
    data: OrderQtyIn,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> OrderOut:
    order = order_service.set_item_qty(session, order_id, item_id, data)
    audit_service.record(
        session,
        "order.item_qty_changed",
        entity_type="order",
        entity_id=order.id,
        payload={"item_id": item_id, "qty_milli": data.qty_milli},
        actor=user.username,
    )
    session.flush()
    return order_service.order_out(session, order)


@router.post("/orders/{order_id}/items/{item_id}/void", response_model=OrderOut)
def void_item(
    order_id: int,
    item_id: int,
    data: ReasonIn,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> OrderOut:
    order = order_service.void_item(session, order_id, item_id, data.reason)
    audit_service.record(
        session,
        "order.item_voided",
        entity_type="order",
        entity_id=order.id,
        payload={"item_id": item_id, "reason": data.reason},
        actor=user.username,
    )
    session.flush()
    return order_service.order_out(session, order)


@router.post("/orders/{order_id}/items/{item_id}/restore", response_model=OrderOut)
def restore_item(
    order_id: int,
    item_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> OrderOut:
    order = order_service.restore_item(session, order_id, item_id)
    audit_service.record(
        session,
        "order.item_restored",
        entity_type="order",
        entity_id=order.id,
        payload={"item_id": item_id},
        actor=user.username,
    )
    session.flush()
    return order_service.order_out(session, order)


@router.post("/orders/{order_id}/discount", response_model=OrderOut)
def set_discount(
    order_id: int,
    data: DiscountIn,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> OrderOut:
    order = order_service.set_discount(session, order_id, data)
    audit_service.record(
        session,
        "order.discount_applied",
        entity_type="order",
        entity_id=order.id,
        payload=data.model_dump(mode="json", exclude={"pin"}),
        actor=user.username,
    )
    session.flush()
    return order_service.order_out(session, order)


@router.delete("/orders/{order_id}/discount", response_model=OrderOut)
def clear_discount(
    order_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> OrderOut:
    order = order_service.clear_discount(session, order_id)
    audit_service.record(
        session,
        "order.discount_removed",
        entity_type="order",
        entity_id=order.id,
        actor=user.username,
    )
    session.flush()
    return order_service.order_out(session, order)


@router.post("/orders/{order_id}/bill", response_model=OrderOut)
def request_bill(
    order_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> OrderOut:
    order = order_service.request_bill(session, order_id)
    audit_service.record(
        session,
        "order.bill_requested",
        entity_type="order",
        entity_id=order.id,
        actor=user.username,
    )
    session.flush()
    return order_service.order_out(session, order)


@router.post("/orders/{order_id}/resume", response_model=OrderOut)
def resume_order(
    order_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> OrderOut:
    order = order_service.resume_order(session, order_id)
    audit_service.record(
        session,
        "order.resumed",
        entity_type="order",
        entity_id=order.id,
        actor=user.username,
    )
    session.flush()
    return order_service.order_out(session, order)


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
def cancel_order(
    order_id: int,
    data: ReasonIn,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> OrderOut:
    order = order_service.cancel_order(session, order_id, data.reason)
    audit_service.record(
        session,
        "order.cancelled",
        entity_type="order",
        entity_id=order.id,
        payload={"reason": data.reason},
        actor=user.username,
    )
    session.flush()
    return order_service.order_out(session, order)


@router.post("/orders/{order_id}/payments", response_model=PaymentResultOut, status_code=201)
def pay(
    order_id: int,
    data: PaymentIn,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> PaymentResultOut:
    order, payment, receipt, fully_paid, created = order_service.pay(
        session, order_id, data, actor=user.username
    )
    # V-12: audit the financial event only once. An idempotent replay returns
    # the original payment without adding a second `payment.received` row.
    if created:
        audit_service.record(
            session,
            "payment.received",
            entity_type="order",
            entity_id=order.id,
            payload={
                "payment_id": payment.id,
                "payment_uuid": payment.uuid,
                "receipt_number": payment.receipt_number,
                "method_id": payment.method_id,
                "amount_minor": payment.amount_minor,
                "received_minor": data.received_minor,
                "change_minor": payment.change_minor,
                "fully_paid": fully_paid,
            },
            actor=user.username,
        )
        session.flush()
        # Auto-print is best-effort and never changes the payment state.
        print_service.maybe_auto_print(session, payment.receipt_number)
    return PaymentResultOut(
        order=order_service.order_out(session, order),
        receipt=receipt,
        fully_paid=fully_paid,
    )


# ---------------- Refunds & payment history ----------------


@router.post("/orders/{order_id}/refunds", response_model=RefundOut, status_code=201)
def create_refund(
    order_id: int,
    data: RefundIn,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> RefundOut:
    refund, created = refund_service.create_refund(session, order_id, data, actor=user.username)
    if created:
        audit_service.record(
            session,
            "refund.created",
            entity_type="order",
            entity_id=order_id,
            payload={
                "refund_id": refund.id,
                "refund_uuid": refund.uuid,
                "amount_minor": refund.total_minor,
                "payment_id": refund.payment_id,
                "reason": refund.reason,
                "restock": bool(refund.restock),
                "receipt_number": refund.receipt_number,
            },
            actor=user.username,
        )
        session.flush()
    return refund_service.refund_out(session, refund)


@router.get("/orders/{order_id}/refunds", response_model=list[RefundOut])
def list_order_refunds(
    order_id: int, session: Session = Depends(get_session)
) -> list[RefundOut]:
    return refund_service.list_refunds(session, order_id)


@router.get("/orders/{order_id}/payments", response_model=list[PaymentHistoryOut])
def list_order_payments(
    order_id: int, session: Session = Depends(get_session)
) -> list[PaymentHistoryOut]:
    return [p for p in refund_service.list_payment_history(session, limit=500) if p.order_id == order_id]


@router.get("/payments", response_model=list[PaymentHistoryOut])
def payment_history(
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    method_id: int | None = None,
    q: str | None = None,
    limit: int = Query(default=200, ge=1, le=500),
    session: Session = Depends(get_session),
) -> list[PaymentHistoryOut]:
    return refund_service.list_payment_history(
        session,
        date_from=date_from,
        date_to=date_to,
        method_id=method_id,
        q=q,
        limit=limit,
    )


@router.get("/receipts/latest", response_model=ReceiptOut | None)
def latest_receipt(session: Session = Depends(get_session)) -> ReceiptOut | None:
    return order_service.latest_receipt(session)


@router.get("/receipts/{receipt_number}", response_model=ReceiptOut)
def get_receipt(receipt_number: int, session: Session = Depends(get_session)) -> ReceiptOut:
    return order_service.receipt_by_number(session, receipt_number)
