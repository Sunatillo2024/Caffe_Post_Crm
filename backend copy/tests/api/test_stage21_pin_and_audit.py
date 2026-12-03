"""Stage 2.1 regressions: discount-PIN policy (V-11) and audit replay (V-12).

The concurrency half of the fix lives in
`tests/integration/test_payment_concurrency.py`, which drives a real uvicorn
process; these tests cover the sequential contract and the legacy-config path.
"""

from __future__ import annotations

import json
import uuid

from sqlalchemy import text

from app.core.security import hash_pin
from app.db.session import SessionLocal
from app.models.system import AppSetting

LOGIN = "/api/v1/auth/login"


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
    product = product_factory(
        f"Stage2.1 choy {uuid.uuid4().hex[:8]}", selling_price_minor=price
    )
    order = client.post(f"/api/v1/tables/{table['id']}/orders").json()
    order = client.post(
        f"/api/v1/orders/{order['id']}/items", json={"product_id": product["id"]}
    ).json()
    return order, product


def _put_pin(client, pin: str):
    return client.put("/api/v1/settings/pos", json={"values": {"pin": pin}})


def _write_pos_row(values: dict) -> None:
    """Write the raw settings row, simulating a pre-V-11 database."""
    with SessionLocal() as session:
        cafe = session.execute(text("SELECT MIN(cafe_id) FROM app_settings")).scalar()
        row = session.get(AppSetting, (cafe, "pos"))
        assert row is not None
        row.value_json = json.dumps(values)
        session.commit()


# ---------------- V-11: one PIN policy for save and use ----------------


def test_pin_below_minimum_is_rejected_at_save(pos_client):
    for pin in ("", "a", "abc", "   "):
        response = _put_pin(pos_client, pin)
        # The empty string clears the PIN by design; only 1..3 chars are invalid.
        if pin == "":
            assert response.status_code == 200, response.text
            assert pos_client.get("/api/v1/settings/pos").json()["pin_set"] is False
            continue
        assert response.status_code == 422, (pin, response.text)
        assert response.json()["code"] == "VALIDATION_ERROR"
        assert response.json()["field_errors"][0]["field"] == "pos.pin"
        assert "4" in response.json()["field_errors"][0]["message"]


def test_pin_above_maximum_is_rejected_at_save(pos_client):
    for pin in ("a" * 13, "a" * 40):
        response = _put_pin(pos_client, pin)
        assert response.status_code == 422, (len(pin), response.text)
        assert response.json()["field_errors"][0]["field"] == "pos.pin"
        assert "12" in response.json()["field_errors"][0]["message"]


def test_pin_boundaries_are_accepted(pos_client):
    for pin in ("1234", "a" * 12):
        response = _put_pin(pos_client, pin)
        assert response.status_code == 200, response.text
        assert response.json()["pin_set"] is True
        assert response.json()["pin_needs_reset"] is False


def test_saved_pin_can_always_authorise_a_discount(pos_client, product_factory):
    assert _put_pin(pos_client, "4321").status_code == 200
    _open_shift(pos_client)
    order, _ = _order_with_item(pos_client, product_factory, price=1000)

    applied = pos_client.post(
        f"/api/v1/orders/{order['id']}/discount",
        json={"amount_minor": 100, "reason": "Doimiy mijoz", "pin": "4321"},
    )
    assert applied.status_code == 200, applied.text
    assert applied.json()["total_minor"] == 900


def test_trimmed_pin_works(pos_client, product_factory):
    response = _put_pin(pos_client, "  4321  ")
    assert response.status_code == 200, response.text
    assert response.json()["pin_set"] is True
    assert response.json()["pin_needs_reset"] is False
    _open_shift(pos_client)
    order, _ = _order_with_item(pos_client, product_factory, price=1000)
    applied = pos_client.post(
        f"/api/v1/orders/{order['id']}/discount",
        json={"amount_minor": 100, "reason": "Doimiy mijoz", "pin": "4321"},
    )
    assert applied.status_code == 200, applied.text


def test_get_never_returns_secret_material(pos_client):
    assert _put_pin(pos_client, "1234").status_code == 200
    body = pos_client.get("/api/v1/settings/pos").json()
    assert body["pin_set"] is True
    assert body["pin_needs_reset"] is False
    assert "pin_hash" not in body
    assert "pin" not in body
    assert "pin_length" not in body
    # The plaintext must not leak into the audit trail either.
    audit = pos_client.get("/api/v1/audit", params={"action": "settings.pos.changed"}).json()
    assert audit["items"]
    assert all("1234" not in (item["payload_json"] or "") for item in audit["items"])


def test_legacy_pin_without_length_is_flagged_but_still_safe(
    pos_client, product_factory
):
    _write_pos_row(
        {
            "allow_negative_stock": False,
            "discount_pin_enabled": True,
            "pin_hash": hash_pin("1234"),
        }
    )
    body = pos_client.get("/api/v1/settings/pos").json()
    assert body["pin_set"] is True
    # The length of a legacy PIN is unknowable, so the owner is asked to reset.
    assert body["pin_needs_reset"] is True

    _open_shift(pos_client)
    order, _ = _order_with_item(pos_client, product_factory, price=1000)
    # The old hash still verifies, so an owner is not locked out mid-shift.
    ok = pos_client.post(
        f"/api/v1/orders/{order['id']}/discount",
        json={"amount_minor": 100, "reason": "Legacy", "pin": "1234"},
    )
    assert ok.status_code == 200, ok.text

    # An invalid PIN is a clean 4xx, never a 500 or a bypass.
    order2, _ = _order_with_item(pos_client, product_factory, price=1000)
    bad = pos_client.post(
        f"/api/v1/orders/{order2['id']}/discount",
        json={"amount_minor": 100, "reason": "Legacy", "pin": "1"},
    )
    assert bad.status_code == 422, bad.text


def test_clearing_pin_disables_pin_gate(pos_client, product_factory):
    assert _put_pin(pos_client, "1234").status_code == 200
    cleared = _put_pin(pos_client, "")
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["pin_set"] is False
    assert cleared.json()["pin_needs_reset"] is False

    _open_shift(pos_client)
    order, _ = _order_with_item(pos_client, product_factory, price=1000)
    applied = pos_client.post(
        f"/api/v1/orders/{order['id']}/discount",
        json={"amount_minor": 100, "reason": "Aksiya"},
    )
    assert applied.status_code == 200, applied.text


# ---------------- V-12 / V-06: replay is not a new financial event ----------


def test_payment_replay_audits_and_counts_once(pos_client, product_factory):
    _open_shift(pos_client)
    order, _ = _order_with_item(pos_client, product_factory, price=1000)
    cash = _cash(pos_client)
    payload = {
        "uuid": "stage21-replay",
        "method_id": cash["id"],
        "amount_minor": 1000,
    }

    first = pos_client.post(
        f"/api/v1/orders/{order['id']}/payments", json=payload
    )
    assert first.status_code == 201, first.text
    receipt_number = first.json()["receipt"]["receipt_number"]

    for _ in range(2):
        replay = pos_client.post(
            f"/api/v1/orders/{order['id']}/payments", json=payload
        )
        assert replay.status_code == 201, replay.text
        assert replay.json()["receipt"]["receipt_number"] == receipt_number

    detail = pos_client.get(f"/api/v1/orders/{order['id']}").json()
    assert len(detail["payments"]) == 1
    assert detail["paid_minor"] == 1000

    audit = pos_client.get(
        "/api/v1/audit", params={"action": "payment.received"}
    ).json()
    assert audit["total"] == 1
    entry = audit["items"][0]
    assert entry["actor"] == "owner"
    assert entry["entity_id"] == str(order["id"])
    recorded = json.loads(entry["payload_json"])
    assert recorded["payment_uuid"] == "stage21-replay"
    assert recorded["receipt_number"] == receipt_number
    assert recorded["amount_minor"] == 1000


def test_replay_does_not_advance_receipt_counter(pos_client, product_factory):
    _open_shift(pos_client)
    order, _ = _order_with_item(pos_client, product_factory, price=1000)
    cash = _cash(pos_client)
    payload = {
        "uuid": "stage21-counter",
        "method_id": cash["id"],
        "amount_minor": 1000,
    }
    first = pos_client.post(f"/api/v1/orders/{order['id']}/payments", json=payload)
    assert first.status_code == 201
    assert first.json()["receipt"]["receipt_number"] == 1

    for _ in range(3):
        pos_client.post(f"/api/v1/orders/{order['id']}/payments", json=payload)

    # The next *new* payment must be number 2: replays consumed no numbers.
    order2, _ = _order_with_item(pos_client, product_factory, price=1000)
    second = pos_client.post(
        f"/api/v1/orders/{order2['id']}/payments",
        json={
            "uuid": "stage21-counter-next",
            "method_id": cash["id"],
            "amount_minor": 1000,
        },
    )
    assert second.status_code == 201, second.text
    assert second.json()["receipt"]["receipt_number"] == 2
