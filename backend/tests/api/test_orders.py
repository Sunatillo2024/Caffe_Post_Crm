"""Order → bill → payment → receipt flow (BUSINESS_RULES §3–§8)."""

from __future__ import annotations


def _open_shift(pos_client, opening: int = 0) -> None:
    response = pos_client.post("/api/v1/cash-shifts/open", json={"opening_balance_minor": opening})
    assert response.status_code == 201, response.text


def _methods(pos_client) -> list[dict]:
    response = pos_client.get("/api/v1/payment-methods")
    assert response.status_code == 200
    return response.json()


def _cash_method(pos_client) -> dict:
    return next(m for m in _methods(pos_client) if m["kind"] == "cash")


def test_order_requires_open_shift(pos_client):
    table_id = pos_client.get("/api/v1/tables").json()[0]["id"]
    response = pos_client.post(f"/api/v1/tables/{table_id}/orders")
    assert response.status_code == 409
    assert response.json()["code"] == "NO_OPEN_SHIFT"


def test_full_order_lifecycle_and_receipt(pos_client, product_factory):
    _open_shift(pos_client, 100_000)
    table = pos_client.get("/api/v1/tables").json()[0]
    tea = product_factory("Choy", selling_price_minor=1500)
    bread = product_factory("Non", selling_price_minor=400)

    opened = pos_client.post(f"/api/v1/tables/{table['id']}/orders")
    assert opened.status_code == 201
    order = opened.json()
    assert order["status"] == "open"
    assert order["total_minor"] == 0

    repeat = pos_client.post(f"/api/v1/tables/{table['id']}/orders").json()
    assert repeat["id"] == order["id"], "opening twice returns the active order"

    added = pos_client.post(
        f"/api/v1/orders/{order['id']}/items",
        json={"product_id": tea["id"], "qty_milli": 2000},
    )
    assert added.status_code == 200
    body = added.json()
    assert body["subtotal_minor"] == 3000
    assert body["items"][0]["name"] == "Choy"
    assert body["items"][0]["qty_milli"] == 2000

    pos_client.post(f"/api/v1/orders/{order['id']}/items", json={"product_id": bread["id"]})
    order = pos_client.get(f"/api/v1/orders/{order['id']}").json()
    assert order["subtotal_minor"] == 3400
    assert order["item_count"] == 2

    discount = pos_client.post(
        f"/api/v1/orders/{order['id']}/discount",
        json={"amount_minor": 400, "reason": "Doimiy mijoz"},
    )
    assert discount.status_code == 200
    assert discount.json()["total_minor"] == 3000
    assert discount.json()["discount_reason"] == "Doimiy mijoz"

    bill = pos_client.post(f"/api/v1/orders/{order['id']}/bill")
    assert bill.status_code == 200
    assert bill.json()["status"] == "awaiting_payment"
    table_state = pos_client.get(f"/api/v1/tables/{table['id']}").json()
    assert table_state["status"] == "payment_pending"

    resumed = pos_client.post(f"/api/v1/orders/{order['id']}/resume")
    assert resumed.json()["status"] == "open"
    assert pos_client.post(f"/api/v1/orders/{order['id']}/bill").status_code == 200

    cash = _cash_method(pos_client)
    over = pos_client.post(
        f"/api/v1/orders/{order['id']}/payments",
        json={"uuid": "pay-over", "method_id": cash["id"], "amount_minor": 5000},
    )
    assert over.status_code == 409
    assert over.json()["code"] == "OUTSTANDING_EXCEEDED"

    first = pos_client.post(
        f"/api/v1/orders/{order['id']}/payments",
        json={"uuid": "pay-partial", "method_id": cash["id"], "amount_minor": 1000},
    )
    assert first.status_code == 201
    assert first.json()["fully_paid"] is False
    assert first.json()["order"]["outstanding_minor"] == 2000
    partial_receipt = first.json()["receipt"]
    assert partial_receipt["receipt_number"] >= 1
    assert partial_receipt["total_minor"] == 3000
    assert len(partial_receipt["items"]) == 2

    final = pos_client.post(
        f"/api/v1/orders/{order['id']}/payments",
        json={
            "uuid": "pay-final",
            "method_id": cash["id"],
            "amount_minor": 2000,
            "received_minor": 2500,
        },
    )
    assert final.status_code == 201
    result = final.json()
    assert result["fully_paid"] is True
    assert result["order"]["status"] == "paid"
    assert result["order"]["outstanding_minor"] == 0
    assert result["receipt"]["change_minor"] == 500
    receipt_no = result["receipt"]["receipt_number"]

    table_state = pos_client.get(f"/api/v1/tables/{table['id']}").json()
    assert table_state["status"] == "available"
    assert table_state["active_order_id"] is None

    register = pos_client.get("/api/v1/cash-register").json()
    assert register["expected_balance_minor"] == 100_000 + 1000 + 2000 - 500
    kinds = [m["type"] for m in register["movements"]]
    assert kinds.count("payment") == 2
    assert "change_given" in kinds

    fetched = pos_client.get(f"/api/v1/receipts/{receipt_no}")
    assert fetched.status_code == 200
    assert fetched.json()["receipt_number"] == receipt_no
    assert pos_client.get("/api/v1/receipts/latest").json()["receipt_number"] == receipt_no
    assert pos_client.get("/api/v1/receipts/9999").status_code == 404

    done = pos_client.post(
        f"/api/v1/orders/{order['id']}/payments",
        json={"uuid": "pay-after-paid", "method_id": cash["id"], "amount_minor": 100},
    )
    assert done.status_code == 409
    assert done.json()["code"] == "ORDER_NOT_PAYABLE"


def test_void_restore_and_cancel(pos_client, product_factory):
    _open_shift(pos_client)
    table = pos_client.get("/api/v1/tables").json()[1]
    product = product_factory("Somsa", selling_price_minor=2500)
    order = pos_client.post(f"/api/v1/tables/{table['id']}/orders").json()
    order = pos_client.post(
        f"/api/v1/orders/{order['id']}/items", json={"product_id": product["id"], "qty_milli": 2000}
    ).json()
    item_id = order["items"][0]["id"]
    assert order["total_minor"] == 5000

    voided = pos_client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/void", json={"reason": "Mijoz rad etdi"}
    ).json()
    assert voided["total_minor"] == 0
    assert voided["items"][0]["status"] == "voided"

    restored = pos_client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/restore").json()
    assert restored["total_minor"] == 5000

    qty = pos_client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}", json={"qty_milli": 1000}
    ).json()
    assert qty["total_minor"] == 2500

    empty_bill = pos_client.post(f"/api/v1/orders/{order['id']}/bill")
    assert empty_bill.status_code == 200
    resumed = pos_client.post(f"/api/v1/orders/{order['id']}/resume")
    assert resumed.json()["status"] == "open"

    cash = _cash_method(pos_client)
    pos_client.post(
        f"/api/v1/orders/{order['id']}/payments",
        json={"uuid": "pay-before-cancel", "method_id": cash["id"], "amount_minor": 500},
    )
    blocked = pos_client.post(f"/api/v1/orders/{order['id']}/cancel", json={"reason": "Xato"})
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "ORDER_HAS_PAYMENTS"


def test_cancel_empty_order_frees_table(pos_client):
    _open_shift(pos_client)
    table = pos_client.get("/api/v1/tables").json()[2]
    order = pos_client.post(f"/api/v1/tables/{table['id']}/orders").json()
    cancelled = pos_client.post(f"/api/v1/orders/{order['id']}/cancel", json={"reason": "Xato ochildi"})
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert pos_client.get(f"/api/v1/tables/{table['id']}").json()["status"] == "available"


def test_stock_consumed_at_close(pos_client, product_factory):
    _open_shift(pos_client)
    cola = product_factory(
        "Cola",
        selling_price_minor=700,
        cost_price_minor=400,
        stock_mode="simple",
        min_stock_milli=1000,
    )
    purchase = pos_client.post(
        "/api/v1/inventory/purchases",
        json={
            "supplier_name": "AquaTrade",
            "items": [{"product_id": cola["id"], "qty_milli": 5000, "unit_cost_minor": 400}],
        },
    )
    assert purchase.status_code == 201
    assert purchase.json()["total_minor"] == 2000

    table = pos_client.get("/api/v1/tables").json()[3]
    order = pos_client.post(f"/api/v1/tables/{table['id']}/orders").json()
    pos_client.post(
        f"/api/v1/orders/{order['id']}/items", json={"product_id": cola["id"], "qty_milli": 3000}
    )
    cash = _cash_method(pos_client)
    result = pos_client.post(
        f"/api/v1/orders/{order['id']}/payments",
        json={"uuid": "pay-stock", "method_id": cash["id"], "amount_minor": 2100},
    )
    assert result.status_code == 201

    level = next(
        l for l in pos_client.get("/api/v1/inventory/levels").json() if l["product_id"] == cola["id"]
    )
    assert level["qty_milli"] == 2000
    assert level["avg_cost_minor"] == 400

    movements = pos_client.get("/api/v1/inventory/movements").json()
    assert [m["type"] for m in movements[:2]] == ["sale", "purchase"]
    assert movements[0]["qty_delta_milli"] == -3000

    item = result.json()["order"]["items"][0]
    assert item["cost_source"] == "simple"
    assert item["unit_cost_minor"] == 400


def test_negative_stock_blocks_close(pos_client, product_factory):
    _open_shift(pos_client)
    water = product_factory("Suv", selling_price_minor=500, stock_mode="simple")
    table = pos_client.get("/api/v1/tables").json()[4]
    order = pos_client.post(f"/api/v1/tables/{table['id']}/orders").json()
    pos_client.post(
        f"/api/v1/orders/{order['id']}/items", json={"product_id": water["id"], "qty_milli": 1000}
    )
    cash = _cash_method(pos_client)
    blocked = pos_client.post(
        f"/api/v1/orders/{order['id']}/payments",
        json={"uuid": "pay-negative", "method_id": cash["id"], "amount_minor": 500},
    )
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "NEGATIVE_STOCK"
    assert "Suv" in blocked.json()["detail"]
    assert pos_client.get(f"/api/v1/orders/{order['id']}").json()["status"] == "open"


def test_active_order_list_with_payments_has_no_duplicate_rows(pos_client, product_factory):
    """`GET /orders?status=active` must unique() its joined eager loads.

    Regression: the POS page returned 500 once an order had a payment because
    SQLAlchemy emitted one row per joined collection row.
    """
    _open_shift(pos_client)
    table = pos_client.get("/api/v1/tables").json()[5]
    tea = product_factory("List choy", selling_price_minor=1000)
    order = pos_client.post(f"/api/v1/tables/{table['id']}/orders").json()
    pos_client.post(
        f"/api/v1/orders/{order['id']}/items",
        json={"product_id": tea["id"], "qty_milli": 2000},
    )
    cash = _cash_method(pos_client)
    for uuid, amount in (("list-pay-1", 500), ("list-pay-2", 500)):
        paid = pos_client.post(
            f"/api/v1/orders/{order['id']}/payments",
            json={"uuid": uuid, "method_id": cash["id"], "amount_minor": amount},
        )
        assert paid.status_code == 201, paid.text

    response = pos_client.get("/api/v1/orders?status=active&limit=50")
    assert response.status_code == 200, response.text
    rows = response.json()
    assert [row["id"] for row in rows].count(order["id"]) == 1
    active = next(row for row in rows if row["id"] == order["id"])
    assert len(active["items"]) == 1
    assert len(active["payments"]) == 2
