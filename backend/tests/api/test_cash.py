"""Cash shift & register endpoints (BUSINESS_RULES C1–C3)."""

from __future__ import annotations


def test_shift_lifecycle_and_reconciliation(pos_client):
    assert pos_client.get("/api/v1/cash-shifts/current").json() is None

    opened = pos_client.post("/api/v1/cash-shifts/open", json={"opening_balance_minor": 50000})
    assert opened.status_code == 201
    shift = opened.json()
    assert shift["opening_balance_minor"] == 50000
    assert shift["status"] == "open"
    assert shift["business_date"]

    second = pos_client.post("/api/v1/cash-shifts/open", json={"opening_balance_minor": 0})
    assert second.status_code == 409
    assert second.json()["code"] == "SHIFT_ALREADY_OPEN"

    register = pos_client.get("/api/v1/cash-register").json()
    assert register["expected_balance_minor"] == 50000
    assert len(register["movements"]) == 1

    add = pos_client.post(
        "/api/v1/cash-register/adjustments",
        json={"type": "adjustment_in", "amount_minor": 10000, "reason": "Mayda pul"},
    )
    assert add.status_code == 201
    assert add.json()["amount_minor"] == 10000

    remove = pos_client.post(
        "/api/v1/cash-register/adjustments",
        json={"type": "adjustment_out", "amount_minor": 5000, "reason": "Bank paket"},
    )
    assert remove.json()["amount_minor"] == -5000

    assert pos_client.get("/api/v1/cash-register").json()["expected_balance_minor"] == 55000

    closed = pos_client.post(
        "/api/v1/cash-shifts/close", json={"counted_closing_minor": 54500}
    )
    assert closed.status_code == 200
    body = closed.json()
    assert body["expected_closing_minor"] == 55000
    assert body["counted_closing_minor"] == 54500
    assert body["difference_minor"] == -500
    assert body["status"] == "closed"

    assert pos_client.get("/api/v1/cash-shifts/current").json() is None
    assert pos_client.get("/api/v1/cash-register").status_code == 409

    detail = pos_client.get(f"/api/v1/cash-shifts/{shift['id']}").json()
    assert len(detail["movements"]) == 3
    assert [m["type"] for m in detail["movements"]] == [
        "opening",
        "adjustment_in",
        "adjustment_out",
    ]


def test_adjustment_requires_reason_and_open_shift(pos_client):
    response = pos_client.post(
        "/api/v1/cash-register/adjustments",
        json={"type": "adjustment_in", "amount_minor": 100, "reason": "x"},
    )
    assert response.status_code == 409
    assert response.json()["code"] == "NO_OPEN_SHIFT"

    pos_client.post("/api/v1/cash-shifts/open", json={"opening_balance_minor": 0})
    blank = pos_client.post(
        "/api/v1/cash-register/adjustments",
        json={"type": "adjustment_in", "amount_minor": 100, "reason": "   "},
    )
    assert blank.status_code == 422
    assert blank.json()["code"] == "VALIDATION_ERROR"


def test_shift_close_requires_open_shift(pos_client):
    response = pos_client.post("/api/v1/cash-shifts/close", json={"counted_closing_minor": 0})
    assert response.status_code == 409
    assert response.json()["code"] == "NO_OPEN_SHIFT"


def test_shift_history_and_audit(pos_client):
    pos_client.post("/api/v1/cash-shifts/open", json={"opening_balance_minor": 1000})
    pos_client.post("/api/v1/cash-shifts/close", json={"counted_closing_minor": 1000})

    history = pos_client.get("/api/v1/cash-shifts").json()
    assert len(history) == 1
    assert history[0]["status"] == "closed"

    opened = pos_client.get("/api/v1/audit", params={"action": "shift.opened"}).json()
    closed = pos_client.get("/api/v1/audit", params={"action": "shift.closed"}).json()
    assert opened["total"] == 1
    assert closed["total"] == 1
