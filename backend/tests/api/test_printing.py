"""ESC/POS printing: durable spool, widths, read-only side effect."""

from __future__ import annotations

import uuid
from pathlib import Path

from app.config import settings


def _open_shift(client) -> None:
    response = client.post("/api/v1/cash-shifts/open", json={"opening_balance_minor": 0})
    assert response.status_code == 201, response.text


def _cash_method(client) -> dict:
    return next(m for m in client.get("/api/v1/payment-methods").json() if m["kind"] == "cash")


def _paid(client, product_factory, price: int = 1200) -> dict:
    table = client.get("/api/v1/tables").json()[0]
    product = product_factory(f"Печать-{uuid.uuid4().hex[:6]}", selling_price_minor=price)
    order = client.post(f"/api/v1/tables/{table['id']}/orders").json()
    order = client.post(
        f"/api/v1/orders/{order['id']}/items",
        json={"product_id": product["id"], "qty_milli": 1000},
    ).json()
    paid = client.post(
        f"/api/v1/orders/{order['id']}/payments",
        json={
            "uuid": str(uuid.uuid4()),
            "method_id": _cash_method(client)["id"],
            "amount_minor": order["total_minor"],
        },
    )
    assert paid.status_code == 201, paid.text
    return paid.json()


def _binary(job: dict) -> bytes:
    return (Path(settings.print_dir) / f"{job['id']}.bin").read_bytes()


def test_print_receipt_is_read_only(pos_client, product_factory):
    _open_shift(pos_client)
    result = _paid(pos_client, product_factory)
    order_id = result["receipt"]["order_id"]
    before = pos_client.get(f"/api/v1/orders/{order_id}").json()

    response = pos_client.post(f"/api/v1/print/receipts/{result['receipt']['receipt_number']}")
    assert response.status_code == 200, response.text
    job = response.json()
    assert job["kind"] == "receipt"
    assert job["receipt_number"] == result["receipt"]["receipt_number"]
    assert job["status"] in {"rendered", "printed"}

    data = _binary(job)
    assert data.startswith(b"\x1b@")  # ESC/POS init
    text = data.decode("cp866", errors="replace")
    assert "ЧЕК" in text
    assert "ИТОГО" in text
    assert "Спасибо" in text

    after = pos_client.get(f"/api/v1/orders/{order_id}").json()
    assert after["status"] == before["status"]
    assert after["paid_minor"] == before["paid_minor"]
    assert after["outstanding_minor"] == before["outstanding_minor"]


def test_58mm_layout_is_narrow(pos_client, product_factory):
    _open_shift(pos_client)
    assert pos_client.put(
        "/api/v1/settings/printer", json={"values": {"width_mm": 58}}
    ).status_code == 200
    result = _paid(pos_client, product_factory)
    job = pos_client.post(
        f"/api/v1/print/receipts/{result['receipt']['receipt_number']}"
    ).json()
    assert job["width_mm"] == 58

    import re

    # Split on LF only: ESC/POS uses 0x1c–0x1e bytes that `splitlines()` would
    # incorrectly treat as line boundaries.
    lines = _binary(job).decode("cp866", errors="replace").split("\n")
    # ESC/POS prefix bytes live on the first line; strip control characters
    # before measuring the printable width.
    printable = [re.sub(r"[\x00-\x08\x0b-\x1f]", "", line) for line in lines]
    # The first line still carries ESC/POS parameter bytes; the layout is
    # measured on the fully printable lines that follow.
    body = [line for line in printable[1:] if line.strip() and "Спасибо" not in line]
    assert any(line.strip() for line in body)
    widths = sorted(((len(line), line) for line in body), reverse=True)
    assert widths[0][0] <= 32, widths[:3]


def test_printer_discovery_and_saved_selection(pos_client):
    response = pos_client.get("/api/v1/print/printers")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["platform"]
    assert isinstance(body["printers"], list)
    assert body["selected"] == ""
    assert body["message"]

    saved = pos_client.put(
        "/api/v1/settings/printer",
        json={"values": {"queue_name": "CafePOS Test Queue", "width_mm": 80, "copies": 2}},
    )
    assert saved.status_code == 200, saved.text
    stored = pos_client.get("/api/v1/settings/printer").json()
    assert stored["queue_name"] == "CafePOS Test Queue"
    assert stored["width_mm"] == 80
    assert stored["copies"] == 2
    assert pos_client.get("/api/v1/print/printers").json()["selected"] == "CafePOS Test Queue"


def test_receipt_has_order_number_table_and_currency(pos_client, product_factory):
    _open_shift(pos_client)
    result = _paid(pos_client, product_factory, price=12345)
    job = pos_client.post(
        f"/api/v1/print/receipts/{result['receipt']['receipt_number']}"
    ).json()
    text = _binary(job).decode("cp866", errors="replace")
    assert f"Заказ №{result['receipt']['order_id']}" in text
    assert "Стол:" in text
    assert "сом" in text
    assert "Naqd" in text or "Наличные" in text


def test_long_product_name_is_wrapped_not_truncated(pos_client, product_factory):
    _open_shift(pos_client)
    long_name = "Сверхдлинноеблюдобезпробеловкотороенужноперенести"
    table = pos_client.get("/api/v1/tables").json()[0]
    product = product_factory(long_name, selling_price_minor=1000)
    order = pos_client.post(f"/api/v1/tables/{table['id']}/orders").json()
    order = pos_client.post(
        f"/api/v1/orders/{order['id']}/items",
        json={"product_id": product["id"], "qty_milli": 1000},
    ).json()
    paid = pos_client.post(
        f"/api/v1/orders/{order['id']}/payments",
        json={
            "uuid": str(uuid.uuid4()),
            "method_id": _cash_method(pos_client)["id"],
            "amount_minor": order["total_minor"],
        },
    ).json()
    job = pos_client.post(
        f"/api/v1/print/receipts/{paid['receipt']['receipt_number']}"
    ).json()
    raw = _binary(job)
    for sequence in (
        b"\x1b@",
        b"\x1bt\x11",
        b"\x1ba\x00",
        b"\x1ba\x01",
        b"\x1d!\x00",
        b"\x1dV\x42\x00",
    ):
        raw = raw.replace(sequence, b"")
    printable = [line for line in raw.decode("cp866", errors="replace").split("\n") if line.strip()]
    too_wide = [line for line in printable if len(line) > 48]
    assert not too_wide, too_wide
    assert long_name in "".join(printable)


def test_test_slip_and_job_list(pos_client):
    job = pos_client.post("/api/v1/print/test").json()
    assert job["kind"] == "test"
    assert pos_client.post(f"/api/v1/print/jobs/{job['id']}/retry").status_code == 200

    jobs = pos_client.get("/api/v1/print/jobs").json()
    assert any(j["id"] == job["id"] for j in jobs)


def test_refund_slip(pos_client, product_factory):
    _open_shift(pos_client)
    result = _paid(pos_client, product_factory)
    order_id = result["receipt"]["order_id"]
    refund = pos_client.post(
        f"/api/v1/orders/{order_id}/refunds",
        json={"uuid": str(uuid.uuid4()), "reason": "Тест", "amount_minor": 600},
    ).json()

    job = pos_client.post(f"/api/v1/print/refunds/{refund['id']}").json()
    assert job["kind"] == "refund"
    text = _binary(job).decode("cp866", errors="replace")
    assert "ВОЗВРАТ" in text
    assert "Тест" in text


def test_print_requires_session(auth, pos_client, product_factory):
    _open_shift(pos_client)
    result = _paid(pos_client, product_factory)
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app(run_migrations_on_start=False)) as c:
        c.headers.update(auth)
        response = c.post(f"/api/v1/print/receipts/{result['receipt']['receipt_number']}")
    assert response.status_code in (401, 403)
