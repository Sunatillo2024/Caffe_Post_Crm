"""Refunds & payment history (master prompt §5, D-039)."""

from __future__ import annotations

import uuid


def _open_shift(client, opening: int = 0) -> dict:
    response = client.post("/api/v1/cash-shifts/open", json={"opening_balance_minor": opening})
    assert response.status_code == 201, response.text
    return response.json()


def _cash_method(client) -> dict:
    methods = client.get("/api/v1/payment-methods").json()
    return next(m for m in methods if m["kind"] == "cash")


def _paid_order(client, product_factory, price: int = 1000, qty: int = 1000) -> tuple[dict, dict]:
    table = client.get("/api/v1/tables").json()[0]
    product = product_factory(f"Позиция-{uuid.uuid4().hex[:6]}", selling_price_minor=price)
    order = client.post(f"/api/v1/tables/{table['id']}/orders").json()
    order = client.post(
        f"/api/v1/orders/{order['id']}/items",
        json={"product_id": product["id"], "qty_milli": qty},
    ).json()
    method = _cash_method(client)
    paid = client.post(
        f"/api/v1/orders/{order['id']}/payments",
        json={
            "uuid": str(uuid.uuid4()),
            "method_id": method["id"],
            "amount_minor": order["total_minor"],
            "received_minor": order["total_minor"],
        },
    )
    assert paid.status_code == 201, paid.text
    return paid.json()["order"], payment_row(client, order["id"])


def payment_row(client, order_id: int) -> dict:
    rows = client.get(f"/api/v1/orders/{order_id}/payments").json()
    assert rows, "order should have a payment"
    return rows[0]


def _refund(client, order_id: int, **body):
    payload = {"uuid": str(uuid.uuid4()), "reason": "Неверный заказ", **body}
    return client.post(f"/api/v1/orders/{order_id}/refunds", json=payload)


def test_partial_refund_and_over_refund_guard(pos_client, product_factory):
    _open_shift(pos_client)
    order, payment = _paid_order(pos_client, product_factory, price=1000)
    order_id = order["id"]
    assert order["total_minor"] == 1000

    first = _refund(pos_client, order_id, amount_minor=400)
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["total_minor"] == 400
    assert body["payment_id"] == payment["id"]
    assert body["created_by"] == "owner"
    assert body["receipt_number"] is not None

    over = _refund(pos_client, order_id, amount_minor=601)
    assert over.status_code == 409
    assert over.json()["code"] == "REFUND_EXCEEDED"

    rest = _refund(pos_client, order_id, amount_minor=600)
    assert rest.status_code == 201, rest.text

    none_left = _refund(pos_client, order_id, amount_minor=1)
    assert none_left.status_code == 409

    history = pos_client.get(f"/api/v1/orders/{order_id}/refunds").json()
    assert [r["total_minor"] for r in history] == [600, 400]


def test_refund_is_idempotent_by_uuid(pos_client, product_factory):
    _open_shift(pos_client)
    order, _ = _paid_order(pos_client, product_factory)
    key = str(uuid.uuid4())
    first = pos_client.post(
        f"/api/v1/orders/{order['id']}/refunds",
        json={"uuid": key, "reason": "Дубль", "amount_minor": 500},
    )
    assert first.status_code == 201
    replay = pos_client.post(
        f"/api/v1/orders/{order['id']}/refunds",
        json={"uuid": key, "reason": "Дубль", "amount_minor": 500},
    )
    assert replay.status_code == 201
    assert replay.json()["id"] == first.json()["id"]
    assert len(pos_client.get(f"/api/v1/orders/{order['id']}/refunds").json()) == 1


def test_cash_refund_hits_shift_ledger(pos_client, product_factory):
    shift = _open_shift(pos_client, opening=10_000)
    order, _ = _paid_order(pos_client, product_factory, price=1000)
    assert _refund(pos_client, order["id"], amount_minor=300).status_code == 201

    detail = pos_client.get(f"/api/v1/cash-shifts/{shift['id']}").json()
    refunds = [m for m in detail["movements"] if m["type"] == "refund"]
    assert len(refunds) == 1
    assert refunds[0]["amount_minor"] == -300

    register = pos_client.get("/api/v1/cash-register").json()
    # 10 000 opening + 1 000 cash sale − 300 refund
    assert register["expected_balance_minor"] == 10_700


def test_refund_requires_open_shift_and_reason(pos_client, product_factory):
    shift = _open_shift(pos_client)
    order, _ = _paid_order(pos_client, product_factory)
    pos_client.post("/api/v1/cash-shifts/close", json={"counted_closing_minor": 1000})
    assert shift["status"] == "open"

    closed = _refund(pos_client, order["id"], amount_minor=100)
    assert closed.status_code == 409
    assert closed.json()["code"] == "NO_OPEN_SHIFT"

    _open_shift(pos_client)
    blank = _refund(pos_client, order["id"], amount_minor=100, reason="")
    assert blank.status_code == 422


def test_refund_reason_and_amount_validation(pos_client, product_factory):
    _open_shift(pos_client)
    order, _ = _paid_order(pos_client, product_factory)
    zero = _refund(pos_client, order["id"], amount_minor=0)
    assert zero.status_code == 422
    huge = _refund(pos_client, order["id"], amount_minor=10_000)
    assert huge.status_code == 409


def test_payment_history_includes_refunded_amount(pos_client, product_factory):
    _open_shift(pos_client)
    order, payment = _paid_order(pos_client, product_factory, price=2000)
    assert _refund(pos_client, order["id"], amount_minor=500).status_code == 201

    rows = pos_client.get("/api/v1/payments").json()
    row = next(r for r in rows if r["id"] == payment["id"])
    assert row["refunded_minor"] == 500
    assert row["amount_minor"] == 2000
    assert row["created_by"] == "owner"

    filtered = pos_client.get(f"/api/v1/payments?q={row['receipt_number']}").json()
    assert [r["id"] for r in filtered] == [payment["id"]]


def test_restock_returns_simple_product(pos_client, product_factory):
    _open_shift(pos_client)
    product = product_factory(
        "Лимонад", selling_price_minor=500, stock_mode="simple", cost_price_minor=200
    )
    purchased = pos_client.post(
        "/api/v1/inventory/purchases",
        json={
            "supplier_name": "Склад",
            "items": [{"product_id": product["id"], "qty_milli": 10_000, "unit_cost_minor": 200}],
        },
    )
    assert purchased.status_code == 201, purchased.text

    table = pos_client.get("/api/v1/tables").json()[0]
    order = pos_client.post(f"/api/v1/tables/{table['id']}/orders").json()
    order = pos_client.post(
        f"/api/v1/orders/{order['id']}/items",
        json={"product_id": product["id"], "qty_milli": 2000},
    ).json()
    method = _cash_method(pos_client)
    paid = pos_client.post(
        f"/api/v1/orders/{order['id']}/payments",
        json={"uuid": str(uuid.uuid4()), "method_id": method["id"], "amount_minor": 1000},
    )
    assert paid.status_code == 201, paid.text

    after_sale = next(
        l for l in pos_client.get("/api/v1/inventory/levels").json() if l["product_id"] == product["id"]
    )
    assert after_sale["qty_milli"] == 8000

    item = order["items"][0]
    response = _refund(
        pos_client,
        order["id"],
        amount_minor=1000,
        items=[{"order_item_id": item["id"], "qty_milli": 2000}],
        restock=True,
    )
    assert response.status_code == 201, response.text
    assert response.json()["restock"] is True
    assert response.json()["items"][0]["qty_milli"] == 2000

    after_refund = next(
        l for l in pos_client.get("/api/v1/inventory/levels").json() if l["product_id"] == product["id"]
    )
    assert after_refund["qty_milli"] == 10_000

    movements = pos_client.get("/api/v1/inventory/movements").json()
    assert any(m["type"] == "sale_return" and m["product_id"] == product["id"] for m in movements)


def test_refund_requires_owner_session(auth, pos_client, product_factory):
    # Create data with the session client, then call without a bearer token.
    _open_shift(pos_client)
    order, _ = _paid_order(pos_client, product_factory)
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app(run_migrations_on_start=False)) as c:
        c.headers.update(auth)
        response = c.post(
            f"/api/v1/orders/{order['id']}/refunds",
            json={"uuid": str(uuid.uuid4()), "reason": "Без сессии", "amount_minor": 100},
        )
    assert response.status_code in (401, 403)
