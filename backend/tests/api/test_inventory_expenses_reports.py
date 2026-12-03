"""Inventory, expenses, reports and dashboard endpoints."""

from __future__ import annotations


def _open_shift(pos_client, opening: int = 0) -> dict:
    response = pos_client.post("/api/v1/cash-shifts/open", json={"opening_balance_minor": opening})
    assert response.status_code == 201, response.text
    return response.json()


def _sell(pos_client, table_index: int, product: dict, qty_milli: int = 1000) -> dict:
    table = pos_client.get("/api/v1/tables").json()[table_index]
    order = pos_client.post(f"/api/v1/tables/{table['id']}/orders").json()
    pos_client.post(
        f"/api/v1/orders/{order['id']}/items",
        json={"product_id": product["id"], "qty_milli": qty_milli},
    )
    cash = next(m for m in pos_client.get("/api/v1/payment-methods").json() if m["kind"] == "cash")
    total = product["selling_price_minor"] * qty_milli // 1000
    paid = pos_client.post(
        f"/api/v1/orders/{order['id']}/payments",
        json={"uuid": f"sell-{order['id']}", "method_id": cash["id"], "amount_minor": total},
    )
    assert paid.status_code == 201, paid.text
    return paid.json()


def test_purchase_updates_weighted_average_cost(pos_client, product_factory):
    sugar = product_factory("Shakar", stock_mode="simple", cost_price_minor=1000)
    assert pos_client.get("/api/v1/inventory/levels").json()[0]["qty_milli"] == 0

    first = pos_client.post(
        "/api/v1/inventory/purchases",
        json={
            "supplier_name": "MegaFood",
            "items": [{"product_id": sugar["id"], "qty_milli": 1000, "unit_cost_minor": 1000}],
        },
    )
    assert first.status_code == 201
    pos_client.post(
        "/api/v1/inventory/purchases",
        json={
            "supplier_name": "MegaFood",
            "supplier_phone": "+996555000111",
            "items": [{"product_id": sugar["id"], "qty_milli": 3000, "unit_cost_minor": 2000}],
        },
    )
    level = pos_client.get("/api/v1/inventory/levels").json()[0]
    assert level["qty_milli"] == 4000
    assert level["avg_cost_minor"] == 1750
    assert level["value_minor"] == 7000

    non_stock = product_factory("Choynak", stock_mode="none")
    rejected = pos_client.post(
        "/api/v1/inventory/purchases",
        json={
            "supplier_name": "MegaFood",
            "items": [{"product_id": non_stock["id"], "qty_milli": 1000, "unit_cost_minor": 10}],
        },
    )
    assert rejected.status_code == 422


def test_stock_adjustments_and_negative_guard(pos_client, product_factory):
    tea = product_factory("Ko'k choy", stock_mode="simple")
    opening = pos_client.post(
        "/api/v1/inventory/adjustments",
        json={"product_id": tea["id"], "type": "opening", "qty_milli": 5000, "reason": "Boshlang'ich"},
    )
    assert opening.status_code == 201
    assert opening.json()["qty_delta_milli"] == 5000

    waste = pos_client.post(
        "/api/v1/inventory/adjustments",
        json={"product_id": tea["id"], "type": "waste", "qty_milli": 1000, "reason": "To'kilgan"},
    )
    assert waste.json()["qty_delta_milli"] == -1000

    too_much = pos_client.post(
        "/api/v1/inventory/adjustments",
        json={"product_id": tea["id"], "type": "waste", "qty_milli": 9000, "reason": "Xato"},
    )
    assert too_much.status_code == 422


def test_cash_expense_needs_shift_and_hits_register(pos_client):
    categories = pos_client.get("/api/v1/expense-categories").json()
    assert categories
    rent = categories[0]

    no_shift = pos_client.post(
        "/api/v1/expenses",
        json={"category_id": rent["id"], "amount_minor": 5000, "method": "cash"},
    )
    assert no_shift.status_code == 409
    assert no_shift.json()["code"] == "NO_OPEN_SHIFT"

    _open_shift(pos_client, 50_000)
    created = pos_client.post(
        "/api/v1/expenses",
        json={
            "category_id": rent["id"],
            "amount_minor": 5000,
            "method": "cash",
            "description": "Dekabr ijarasi",
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["category_name"] == rent["name"]
    assert body["method"] == "cash"

    register = pos_client.get("/api/v1/cash-register").json()
    assert register["expected_balance_minor"] == 45_000
    assert any(m["type"] == "expense" and m["amount_minor"] == -5000 for m in register["movements"])

    card = pos_client.post(
        "/api/v1/expenses",
        json={"category_id": rent["id"], "amount_minor": 7000, "method": "card"},
    )
    assert card.status_code == 201
    assert pos_client.get("/api/v1/cash-register").json()["expected_balance_minor"] == 45_000

    listed = pos_client.get("/api/v1/expenses").json()
    assert len(listed) == 2


def test_reports_and_dashboard_reflect_real_sales(pos_client, product_factory):
    shift = _open_shift(pos_client, 10_000)
    tea = product_factory("Limon choy", selling_price_minor=2000, cost_price_minor=500)
    result = _sell(pos_client, 0, tea, 2000)

    summary = pos_client.get("/api/v1/reports/summary", params={"from": shift["business_date"]})
    assert summary.status_code == 200
    data = summary.json()
    assert data["gross_sales_minor"] == 4000
    assert data["net_sales_minor"] == 4000
    # stock_mode=none still snapshots the manually entered cost price
    assert data["cogs_minor"] == 1000
    assert data["gross_profit_minor"] == 3000
    assert data["receipts_count"] == 1
    assert data["payments_by_method"][0]["amount_minor"] == 4000

    expense_category = pos_client.get("/api/v1/expense-categories").json()[0]
    pos_client.post(
        "/api/v1/expenses",
        json={"category_id": expense_category["id"], "amount_minor": 1000, "method": "cash"},
    )
    data = pos_client.get("/api/v1/reports/summary").json()
    assert data["expenses_minor"] == 1000
    assert data["net_profit_minor"] == data["gross_profit_minor"] - 1000

    products = pos_client.get("/api/v1/reports/products").json()
    assert products[0]["name"] == "Limon choy"
    assert products[0]["revenue_minor"] == 4000

    cash = pos_client.get("/api/v1/reports/cash").json()
    assert cash[0]["payments_in_minor"] == 4000
    assert cash[0]["expenses_out_minor"] == 1000

    dashboard = pos_client.get("/api/v1/dashboard").json()
    assert dashboard["today"]["gross_sales_minor"] == 4000
    assert dashboard["orders_today"] == 1
    assert dashboard["recent_payments"][0]["receipt_number"] == result["receipt"]["receipt_number"]
    assert dashboard["shift"]["id"] == shift["id"]
    assert dashboard["expected_balance_minor"] == 13_000
    assert dashboard["active_orders"] == []


def test_inventory_report_shows_received_and_issued(pos_client, product_factory):
    shift = _open_shift(pos_client)
    beans = product_factory(
        "Kofe donasi", stock_mode="simple", cost_price_minor=800, selling_price_minor=1500
    )
    purchased = pos_client.post(
        "/api/v1/inventory/purchases",
        json={
            "supplier_name": "MegaFood",
            "items": [{"product_id": beans["id"], "qty_milli": 2000, "unit_cost_minor": 800}],
        },
    )
    assert purchased.status_code == 201
    _sell(pos_client, 0, beans, 1000)

    report = pos_client.get(
        "/api/v1/reports/inventory", params={"from": shift["business_date"]}
    )
    assert report.status_code == 200, report.text
    row = next(r for r in report.json() if r["product_id"] == beans["id"])
    assert row["received_milli"] == 2000
    assert row["issued_milli"] == 1000
    assert row["balance_milli"] == 1000
    assert row["value_minor"] == 800


def test_telegram_settings_and_outbox(pos_client):
    initial = pos_client.get("/api/v1/telegram/settings").json()
    assert initial["token_set"] is False
    assert initial["enabled"] is False

    saved = pos_client.put(
        "/api/v1/telegram/settings",
        json={
            "bot_token": "123:abc",
            "owner_chat_id": "551234567",
            "report_time": "20:00",
            "enabled": True,
        },
    )
    assert saved.status_code == 200
    body = saved.json()
    assert body["owner_chat_id"] == "551234567"
    assert body["enabled"] is True
    assert body["token_set"] is True
    assert "bot_token" not in body

    assert pos_client.get("/api/v1/settings/telegram").status_code == 404

    queued = pos_client.post("/api/v1/telegram/test")
    assert queued.status_code == 201
    assert queued.json()["status"] == "pending"
    outbox = pos_client.get("/api/v1/telegram/outbox").json()
    assert len(outbox) == 1
    assert pos_client.get("/api/v1/telegram/logs").json() == []
