"""Stage 2 regressions: auth/RBAC, payment idempotency, change, discount PIN,
settings allow-list and login lockout.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from app.config import settings

LOGIN = "/api/v1/auth/login"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _open_shift(client, opening: int = 0) -> dict:
    response = client.post(
        "/api/v1/cash-shifts/open", json={"opening_balance_minor": opening}
    )
    assert response.status_code == 201, response.text
    return response.json()


def _cash(client) -> dict:
    methods = client.get("/api/v1/payment-methods").json()
    return next(m for m in methods if m["kind"] == "cash")


def _order_with_item(client, product_factory, price: int = 1000) -> tuple[dict, dict]:
    table = client.get("/api/v1/tables").json()[0]
    product = product_factory("Stage2 choy", selling_price_minor=price)
    order = client.post(f"/api/v1/tables/{table['id']}/orders").json()
    order = client.post(
        f"/api/v1/orders/{order['id']}/items", json={"product_id": product["id"]}
    ).json()
    return order, product


# ---------------- C-01: session-bound POS surface ----------------


def test_pos_routes_reject_transport_token_without_session(client):
    """The launch token alone is not a cashier login."""
    assert client.get("/api/v1/tables").status_code == 401
    assert client.post("/api/v1/cash-shifts/open", json={"opening_balance_minor": 0}).status_code == 401
    assert client.get("/api/v1/settings/cafe").status_code == 401
    assert client.post("/api/v1/backups").status_code == 401
    assert client.get("/api/v1/reports/summary").status_code == 401
    assert client.get("/api/v1/bootstrap").status_code == 401


def test_admin_session_cannot_use_pos_surface(client):
    login = client.post(LOGIN, json={"pin": "0000"})
    assert login.status_code == 200
    token = login.json()["access_token"]

    response = client.get("/api/v1/tables", headers=bearer(token))
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"

    response = client.post(
        "/api/v1/cash-shifts/open",
        json={"opening_balance_minor": 0},
        headers=bearer(token),
    )
    assert response.status_code == 403


def test_audit_and_ledger_record_the_real_actor(pos_client):
    _open_shift(pos_client, 10_000)

    entries = pos_client.get("/api/v1/audit", params={"action": "shift.opened"}).json()
    assert entries["total"] == 1
    assert entries["items"][0]["actor"] == "owner"

    register = pos_client.get("/api/v1/cash-register").json()
    assert register["movements"][0]["created_by"] == "owner"


# ---------------- C-02: payment idempotency ----------------


def test_repeated_payment_uuid_returns_original_result(pos_client, product_factory):
    _open_shift(pos_client, 0)
    order, _ = _order_with_item(pos_client, product_factory)
    cash = _cash(pos_client)
    payload = {
        "uuid": "stage2-idem-1",
        "method_id": cash["id"],
        "amount_minor": 1000,
    }

    first = pos_client.post(f"/api/v1/orders/{order['id']}/payments", json=payload)
    assert first.status_code == 201, first.text
    replay = pos_client.post(f"/api/v1/orders/{order['id']}/payments", json=payload)
    assert replay.status_code == 201, replay.text

    assert replay.json()["receipt"]["receipt_number"] == first.json()["receipt"]["receipt_number"]
    assert replay.json()["order"]["payments"][0]["id"] == first.json()["order"]["payments"][0]["id"]
    assert len(replay.json()["order"]["payments"]) == 1

    register = pos_client.get("/api/v1/cash-register").json()
    assert [m["type"] for m in register["movements"]].count("payment") == 1
    assert register["expected_balance_minor"] == 1000


def test_payment_uuid_reuse_with_different_amount_is_rejected(pos_client, product_factory):
    _open_shift(pos_client, 0)
    order, _ = _order_with_item(pos_client, product_factory)
    cash = _cash(pos_client)
    base = {"uuid": "stage2-idem-conflict", "method_id": cash["id"], "amount_minor": 500}
    assert pos_client.post(f"/api/v1/orders/{order['id']}/payments", json=base).status_code == 201

    conflict = pos_client.post(
        f"/api/v1/orders/{order['id']}/payments",
        json={**base, "amount_minor": 400},
    )
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "IDEMPOTENCY_CONFLICT"


# ---------------- C-03: server-computed change ----------------


def test_cash_change_is_computed_by_the_server(pos_client, product_factory):
    _open_shift(pos_client, 0)
    order, _ = _order_with_item(pos_client, product_factory, price=1000)
    cash = _cash(pos_client)

    paid = pos_client.post(
        f"/api/v1/orders/{order['id']}/payments",
        json={
            "uuid": "stage2-change",
            "method_id": cash["id"],
            "amount_minor": 1000,
            "received_minor": 5000,
        },
    )
    assert paid.status_code == 201, paid.text
    assert paid.json()["receipt"]["change_minor"] == 4000
    assert paid.json()["order"]["payments"][0]["change_minor"] == 4000

    register = pos_client.get("/api/v1/cash-register").json()
    amounts = {m["type"]: m["amount_minor"] for m in register["movements"]}
    assert amounts["payment"] == 1000
    assert amounts["change_given"] == -4000
    assert register["expected_balance_minor"] == -3000


def test_received_less_than_amount_is_rejected(pos_client, product_factory):
    _open_shift(pos_client, 0)
    order, _ = _order_with_item(pos_client, product_factory, price=1000)
    cash = _cash(pos_client)

    response = pos_client.post(
        f"/api/v1/orders/{order['id']}/payments",
        json={
            "uuid": "stage2-short",
            "method_id": cash["id"],
            "amount_minor": 1000,
            "received_minor": 500,
        },
    )
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert pos_client.get(f"/api/v1/orders/{order['id']}").json()["status"] == "open"


def test_non_cash_payment_cannot_have_change(pos_client, product_factory):
    _open_shift(pos_client, 0)
    order, _ = _order_with_item(pos_client, product_factory, price=1000)
    methods = pos_client.get("/api/v1/payment-methods").json()
    card = next(m for m in methods if m["kind"] != "cash")

    response = pos_client.post(
        f"/api/v1/orders/{order['id']}/payments",
        json={
            "uuid": "stage2-card",
            "method_id": card["id"],
            "amount_minor": 1000,
            "received_minor": 2000,
        },
    )
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


# ---------------- C-06: discount PIN ----------------


def test_discount_requires_configured_pin(pos_client, product_factory):
    assert (
        pos_client.put("/api/v1/settings/pos", json={"values": {"pin": "1234"}}).status_code
        == 200
    )
    _open_shift(pos_client, 0)
    order, _ = _order_with_item(pos_client, product_factory, price=1000)

    missing = pos_client.post(
        f"/api/v1/orders/{order['id']}/discount",
        json={"amount_minor": 100, "reason": "Doimiy mijoz"},
    )
    assert missing.status_code == 403
    assert missing.json()["code"] == "DISCOUNT_PIN_REQUIRED"

    wrong = pos_client.post(
        f"/api/v1/orders/{order['id']}/discount",
        json={"amount_minor": 100, "reason": "Doimiy mijoz", "pin": "9999"},
    )
    assert wrong.status_code == 403
    assert wrong.json()["code"] == "INVALID_DISCOUNT_PIN"

    applied = pos_client.post(
        f"/api/v1/orders/{order['id']}/discount",
        json={"amount_minor": 100, "reason": "Doimiy mijoz", "pin": "1234"},
    )
    assert applied.status_code == 200, applied.text
    assert applied.json()["total_minor"] == 900

    audit = pos_client.get("/api/v1/audit", params={"action": "order.discount_applied"}).json()
    assert audit["items"][0]["actor"] == "owner"
    assert "1234" not in audit["items"][0]["payload_json"]


def test_discount_without_configured_pin_still_works(pos_client, product_factory):
    _open_shift(pos_client, 0)
    order, _ = _order_with_item(pos_client, product_factory, price=1000)

    applied = pos_client.post(
        f"/api/v1/orders/{order['id']}/discount",
        json={"amount_minor": 100, "reason": "Aksiya"},
    )
    assert applied.status_code == 200


# ---------------- H-11: settings allow-list ----------------


def test_settings_reject_unknown_keys_and_secrets(pos_client):
    unknown = pos_client.put(
        "/api/v1/settings/cafe", json={"values": {"hacked": True}}
    )
    assert unknown.status_code == 422
    assert unknown.json()["code"] == "VALIDATION_ERROR"
    assert unknown.json()["field_errors"][0]["field"] == "cafe.hacked"

    secret = pos_client.put(
        "/api/v1/settings/pos", json={"values": {"pin_hash": "forged"}}
    )
    assert secret.status_code == 422
    assert secret.json()["field_errors"][0]["field"] == "pos.pin_hash"

    bad_type = pos_client.put(
        "/api/v1/settings/backup", json={"values": {"interval_hours": "soon"}}
    )
    assert bad_type.status_code == 422

    bad_choice = pos_client.put(
        "/api/v1/settings/printer", json={"values": {"width_mm": 120}}
    )
    assert bad_choice.status_code == 422
    assert pos_client.get("/api/v1/settings/printer").json()["width_mm"] == 80


def test_settings_accept_valid_values(pos_client):
    response = pos_client.put(
        "/api/v1/settings/printer",
        json={"values": {"width_mm": 58, "copies": 2}},
    )
    assert response.status_code == 200
    assert response.json()["width_mm"] == 58
    assert response.json()["copies"] == 2


# ---------------- H-08: login lockout ----------------


def test_login_lockout_after_repeated_failures(client, monkeypatch):
    monkeypatch.setattr(settings, "login_max_attempts", 2)
    monkeypatch.setattr(settings, "login_lockout_seconds", 60)

    first = client.post(LOGIN, json={"pin": "1111"})
    second = client.post(LOGIN, json={"pin": "2222"})
    assert first.status_code == 401
    assert second.status_code == 401

    locked = client.post(LOGIN, json={"pin": "1010"})
    assert locked.status_code == 429
    assert locked.json()["code"] == "TOO_MANY_ATTEMPTS"
    # The lockout message must not reveal whether the PIN exists.
    assert "owner" not in locked.json()["detail"]
    assert "1010" not in locked.json()["detail"]


def test_successful_login_clears_failure_counter(client, monkeypatch):
    monkeypatch.setattr(settings, "login_max_attempts", 2)
    assert client.post(LOGIN, json={"pin": "1111"}).status_code == 401
    assert client.post(LOGIN, json={"pin": "1010"}).status_code == 200
    assert client.post(LOGIN, json={"pin": "1111"}).status_code == 401
    # Only one failure since the successful login reset the counter.
    assert client.post(LOGIN, json={"pin": "1010"}).status_code == 200


def test_concurrent_replay_with_same_uuid_never_duplicates_money(pos_client, product_factory):
    """Concurrent retries of one payment must all succeed and write one payment."""
    _open_shift(pos_client, 0)
    order, _ = _order_with_item(pos_client, product_factory)
    cash = _cash(pos_client)
    payload = {
        "uuid": "stage2-concurrent-1",
        "method_id": cash["id"],
        "amount_minor": 1000,
    }

    def send(_: int):
        return pos_client.post(f"/api/v1/orders/{order['id']}/payments", json=payload)

    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(send, range(4)))

    assert [r.status_code for r in responses] == [201] * 4, [
        (r.status_code, r.text) for r in responses
    ]
    numbers = {r.json()["receipt"]["receipt_number"] for r in responses}
    assert len(numbers) == 1

    detail = pos_client.get(f"/api/v1/orders/{order['id']}").json()
    assert len(detail["payments"]) == 1
    register = pos_client.get("/api/v1/cash-register").json()
    assert [m["type"] for m in register["movements"]].count("payment") == 1
    assert register["expected_balance_minor"] == 1000
