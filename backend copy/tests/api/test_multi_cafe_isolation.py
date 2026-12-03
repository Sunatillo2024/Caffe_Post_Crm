"""Multi-cafe isolation regressions.

Every business record belongs to exactly one cafe. These tests drive the real
HTTP API: a cafe owner can only see and mutate its own data, a foreign id is
reported as 404 (never 403 with a hint), and the platform admin still sees
each cafe separately.
"""

from __future__ import annotations

import uuid

LOGIN = "/api/v1/auth/login"


def _login(client, pin: str) -> str:
    response = client.post(LOGIN, json={"pin": pin})
    assert response.status_code == 200, response.text
    token = f"Bearer {response.json()['access_token']}"
    client.headers["Authorization"] = token
    return token


def _use(client, token: str) -> None:
    client.headers["Authorization"] = token


def _create_cafe(client, name: str, username: str, pin: str) -> dict:
    response = client.post(
        "/api/v1/admin/cafes",
        json={
            "name": name,
            "address": "Tashkent",
            "owner_username": username,
            "owner_pin": pin,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create(client, path: str, payload: dict) -> dict:
    response = client.post(path, json=payload)
    assert response.status_code in (200, 201), response.text
    return response.json()


def _open_shift(client) -> dict:
    return _create(client, "/api/v1/cash-shifts/open", {"opening_balance_minor": 0})


def _cash_method(client) -> dict:
    return next(
        m for m in client.get("/api/v1/payment-methods").json() if m["kind"] == "cash"
    )


def _paid_order(client, table_id: int, product_id: int, price: int) -> dict:
    order = _create(client, f"/api/v1/tables/{table_id}/orders", {})
    order = _create(
        client, f"/api/v1/orders/{order['id']}/items", {"product_id": product_id}
    )
    method = _cash_method(client)
    paid = client.post(
        f"/api/v1/orders/{order['id']}/payments",
        json={
            "uuid": str(uuid.uuid4()),
            "method_id": method["id"],
            "amount_minor": price,
        },
    )
    assert paid.status_code == 201, paid.text
    return paid.json()


def test_owner_sees_only_own_catalog_and_tables(client):
    admin = _login(client, "0000")
    cafe_a = _create_cafe(client, "Cafe A", "owner-a", "1111")
    cafe_b = _create_cafe(client, "Cafe B", "owner-b", "2222")

    token_a = _login(client, "1111")
    token_b = _login(client, "2222")

    _use(client, token_a)
    category = _create(client, "/api/v1/categories", {"name": "Choy"})
    product = _create(
        client,
        "/api/v1/products",
        {"name": "Kok choy", "category_id": category["id"], "selling_price_minor": 150000},
    )
    table_a = _create(client, "/api/v1/tables", {"number": 1, "name": "Stol 1"})

    # A foreign category cannot be used even when its raw id is supplied.
    _use(client, token_b)
    cross = client.post(
        "/api/v1/products",
        json={
            "name": "Begona",
            "category_id": category["id"],
            "selling_price_minor": 1000,
        },
    )
    assert cross.status_code == 422, cross.text
    assert client.get("/api/v1/categories").json() == []
    assert client.get("/api/v1/products").json() == []
    assert client.get(f"/api/v1/products/{product['id']}").status_code == 404
    assert (
        client.patch(
            f"/api/v1/products/{product['id']}", json={"selling_price_minor": 1}
        ).status_code
        == 404
    )

    # Both cafes may own table #1, but duplicates inside one cafe are rejected.
    table_b = _create(client, "/api/v1/tables", {"number": 1, "name": "Stol 1"})
    assert table_b["id"] != table_a["id"]
    dupe = client.post("/api/v1/tables", json={"number": 1})
    assert dupe.status_code == 409
    assert dupe.json()["code"] == "DUPLICATE_TABLE"
    assert client.get(f"/api/v1/tables/{table_a['id']}").status_code == 404
    assert client.put(
        f"/api/v1/tables/{table_a['id']}", json={"name": "hack"}
    ).status_code == 404

    # Admin sees both cafes with independent counters.
    _use(client, admin)
    stats = {row["cafe_id"]: row for row in client.get("/api/v1/admin/cafes/stats").json()}
    assert stats[cafe_a["id"]]["products_count"] == 1
    assert stats[cafe_a["id"]]["tables_count"] == 1
    assert stats[cafe_b["id"]]["products_count"] == 0
    assert stats[cafe_b["id"]]["tables_count"] == 1
    assert stats[cafe_a["id"]]["orders_count"] == 0
    assert stats[cafe_b["id"]]["revenue_minor"] == 0


def test_money_and_history_are_isolated_between_cafes(client):
    admin = _login(client, "0000")
    cafe_a = _create_cafe(client, "Money A", "money-a", "3333")
    cafe_b = _create_cafe(client, "Money B", "money-b", "4444")
    token_a = _login(client, "3333")
    token_b = _login(client, "4444")

    _use(client, token_a)
    table = _create(client, "/api/v1/tables", {"number": 7})
    product = _create(
        client, "/api/v1/products", {"name": "Lagmon", "selling_price_minor": 350000}
    )
    _open_shift(client)
    paid = _paid_order(client, table["id"], product["id"], 350000)
    order_id = paid["order"]["id"]
    receipt_number = paid["receipt"]["receipt_number"]

    # Cafe B is empty: no orders, payments, receipts, revenue or shift.
    _use(client, token_b)
    assert client.get("/api/v1/orders").json() == []
    assert client.get("/api/v1/orders", params={"status": "all"}).json() == []
    assert client.get(f"/api/v1/orders/{order_id}").status_code == 404
    assert client.get("/api/v1/payments").json() == []
    assert client.get("/api/v1/receipts/latest").json() is None
    assert (
        client.get(f"/api/v1/receipts/{receipt_number}").status_code == 404
    )
    assert client.get("/api/v1/cash-shifts/current").json() is None
    today = client.get("/api/v1/reports/summary").json()
    assert today["gross_sales_minor"] == 0
    assert today["orders_count"] == 0
    dashboard = client.get("/api/v1/owner/dashboard").json()
    assert dashboard["today"]["gross_sales_minor"] == 0
    assert dashboard["orders_today"] == 0

    # A cannot be tricked into paying/reporting B's records either.
    _use(client, token_a)
    assert client.get(f"/api/v1/orders/{order_id}").status_code == 200
    assert client.get("/api/v1/payments").json()[0]["amount_minor"] == 350000

    _use(client, admin)
    stats = {row["cafe_id"]: row for row in client.get("/api/v1/admin/cafes/stats").json()}
    assert stats[cafe_a["id"]]["revenue_minor"] == 350000
    assert stats[cafe_a["id"]]["orders_count"] == 1
    assert stats[cafe_b["id"]]["revenue_minor"] == 0
    assert stats[cafe_b["id"]]["orders_count"] == 0


def test_table_cannot_be_removed_while_order_is_active(client):
    _login(client, "0000")
    _create_cafe(client, "Tables", "table-owner", "5555")
    _use(client, _login(client, "5555"))
    table = _create(client, "/api/v1/tables", {"number": 3, "capacity": 6})
    assert table["capacity"] == 6
    empty = _create(client, "/api/v1/tables", {"number": 4})
    assert client.delete(f"/api/v1/tables/{empty['id']}").status_code == 200
    assert client.get(f"/api/v1/tables/{empty['id']}").json()["status"] == "inactive"

    _open_shift(client)
    _create(client, f"/api/v1/tables/{table['id']}/orders", {})
    blocked = client.delete(f"/api/v1/tables/{table['id']}")
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "TABLE_HAS_ACTIVE_ORDER"


def test_new_cafe_starts_empty_with_own_settings(client):
    _login(client, "0000")
    cafe = _create_cafe(client, "Fresh", "fresh-owner", "6666")
    _use(client, _login(client, "6666"))

    assert client.get("/api/v1/orders", params={"status": "all"}).json() == []
    assert client.get("/api/v1/products").json() == []
    assert client.get("/api/v1/categories").json() == []
    assert client.get("/api/v1/tables").json() == []
    assert client.get("/api/v1/payments").json() == []
    assert client.get("/api/v1/cash-shifts").json() == []
    assert client.get("/api/v1/reports/summary").json()["net_sales_minor"] == 0
    methods = client.get("/api/v1/payment-methods").json()
    assert {m["name"] for m in methods} >= {"Naqd", "Karta"}

    settings = client.put(
        "/api/v1/settings/cafe",
        json={"values": {"name": "Fresh Cafe", "address": "Samarkand"}},
    )
    assert settings.status_code == 200, settings.text
    assert settings.json()["name"] == "Fresh Cafe"
    assert client.get("/api/v1/settings/cafe").json()["name"] == "Fresh Cafe"

    # The setting did not leak into the first cafe.
    _use(client, _login(client, "1010"))
    assert client.get("/api/v1/settings/cafe").json()["name"] != "Fresh Cafe"
    assert cafe["id"] != 1


def test_cross_cafe_image_upload_is_not_found(client):
    _login(client, "0000")
    _create_cafe(client, "Photo A", "photo-a", "7777")
    _create_cafe(client, "Photo B", "photo-b", "8888")
    _use(client, _login(client, "7777"))
    product = _create(
        client, "/api/v1/products", {"name": "Photo choy", "selling_price_minor": 1000}
    )
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    uploaded = client.post(
        f"/api/v1/products/{product['id']}/image",
        files={"file": ("p.png", png, "image/png")},
    )
    assert uploaded.status_code == 200, uploaded.text
    path = uploaded.json()["image_path"]

    _use(client, _login(client, "8888"))
    assert (
        client.post(
            f"/api/v1/products/{product['id']}/image",
            files={"file": ("p.png", png, "image/png")},
        ).status_code
        == 404
    )
    # Public media serving only exposes a random filename; the owner's product
    # still cannot be listed or edited from another cafe.
    assert client.get(f"/api/v1/products/{product['id']}").status_code == 404
    assert path
