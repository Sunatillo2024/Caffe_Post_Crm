"""ESC/POS printing: durable spool, widths, read-only side effect."""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest

from app.config import settings
from app.services import print_service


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


def test_printer_transport_setting(pos_client):
    stored = pos_client.get("/api/v1/settings/printer").json()
    assert stored["transport"] == "browser"  # Wi-Fi default: workstation browser prints

    assert pos_client.put(
        "/api/v1/settings/printer", json={"values": {"transport": "native"}}
    ).status_code == 200
    assert pos_client.get("/api/v1/settings/printer").json()["transport"] == "native"

    bad = pos_client.put(
        "/api/v1/settings/printer", json={"values": {"transport": "usb"}}
    )
    assert bad.status_code == 422
    assert pos_client.get("/api/v1/settings/printer").json()["transport"] == "native"


def test_auto_print_never_duplicates_in_browser_mode(pos_client, product_factory):
    """Browser transport prints on the workstation; the backend must stay quiet."""
    _open_shift(pos_client)
    pos_client.put(
        "/api/v1/settings/printer",
        json={"values": {"transport": "browser", "enabled": True, "auto_print": True,
                        "queue_name": "CafePOS Test Queue"}},
    )
    before = len(pos_client.get("/api/v1/print/jobs").json())
    _paid(pos_client, product_factory)
    assert len(pos_client.get("/api/v1/print/jobs").json()) == before


def test_auto_print_runs_once_in_native_mode(pos_client, product_factory):
    _open_shift(pos_client)
    pos_client.put(
        "/api/v1/settings/printer",
        json={"values": {"transport": "native", "enabled": True, "auto_print": True,
                        "queue_name": "CafePOS Test Queue"}},
    )
    before = len(pos_client.get("/api/v1/print/jobs").json())
    result = _paid(pos_client, product_factory)
    jobs = pos_client.get("/api/v1/print/jobs").json()
    assert len(jobs) == before + 1
    match = [j for j in jobs if j["receipt_number"] == result["receipt"]["receipt_number"]]
    assert len(match) == 1  # exactly one job, never a duplicate
    assert match[0]["copies"] == 1


def test_print_requires_session(auth, pos_client, product_factory):
    _open_shift(pos_client)
    result = _paid(pos_client, product_factory)
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app(run_migrations_on_start=False)) as c:
        c.headers.update(auth)
        response = c.post(f"/api/v1/print/receipts/{result['receipt']['receipt_number']}")
    assert response.status_code in (401, 403)


# ----------------------------------------------------------------
# Windows spooler behaviour (simulated: no Windows host in this suite).
# The fake module mirrors the pywin32 calls `print_service` makes, so the
# default-printer fallback and the port-free discovery logic are exercised
# without hardcoding any port name.
# ----------------------------------------------------------------


class _FakeSpooler:
    PRINTER_ENUM_LOCAL = 2
    PRINTER_ENUM_CONNECTIONS = 4

    def __init__(self, names: list[str], default: str | None, status: int = 0):
        self.names = list(names)
        self.default = default
        self.status = status
        self.documents: list[object] = []

    def EnumPrinters(self, flags, server, level):
        return [{"pPrinterName": name, "Status": self.status} for name in self.names]

    def GetDefaultPrinter(self):
        if not self.default:
            raise RuntimeError("no default printer")
        return self.default

    def OpenPrinter(self, name):
        if name not in self.names:
            raise OSError(1801, "printer not found")
        return name

    def GetPrinter(self, handle, level):
        return {"Status": self.status}

    def StartDocPrinter(self, handle, level, doc):
        self.documents.append(doc[0])

    def StartPagePrinter(self, handle):
        pass

    def WritePrinter(self, handle, data):
        self.documents.append(data)
        return len(data)

    def EndPagePrinter(self, handle):
        pass

    def EndDocPrinter(self, handle):
        pass

    def ClosePrinter(self, handle):
        pass


@pytest.fixture
def windows_spooler(monkeypatch):
    """Run printer code on a simulated Windows host with the given queues."""

    def install(*, names: list[str], default: str | None, status: int = 0) -> _FakeSpooler:
        fake = _FakeSpooler(names=names, default=default, status=status)
        monkeypatch.setattr(print_service.sys, "platform", "win32")
        monkeypatch.setitem(sys.modules, "win32print", fake)
        return fake

    return install


def test_windows_lists_all_installed_printers(windows_spooler):
    windows_spooler(names=["XP-58C", "HP LaserJet"], default="XP-58C")
    printers, default, message = print_service._windows_printers()
    assert [p.name for p in printers] == ["XP-58C", "HP LaserJet"]
    assert printers[0].is_default is True
    assert printers[1].is_default is False
    assert default == "XP-58C"
    assert message is None


def test_windows_default_printer_is_used_when_none_selected(windows_spooler):
    fake = windows_spooler(names=["XP-58C"], default="XP-58C")
    ok, status, error, used = print_service._send_raw("", b"\x1b@receipt")
    assert (ok, status, error, used) == (True, "printed", None, "XP-58C")
    assert b"\x1b@receipt" in fake.documents


def test_windows_explicit_selection_wins_over_default(windows_spooler):
    windows_spooler(names=["XP-58C", "HP LaserJet"], default="HP LaserJet")
    ok, status, _error, used = print_service._send_raw("XP-58C", b"x")
    assert (ok, status, used) == (True, "printed", "XP-58C")


def test_windows_missing_selected_printer_reports_actionable_error(windows_spooler):
    fake = windows_spooler(names=["XP-58C"], default="XP-58C")
    ok, status, error, used = print_service._send_raw("Old Queue", b"x")
    assert ok is False
    assert status == "failed"
    assert "Old Queue" in error
    assert "обновите список" in error
    assert used == "Old Queue"
    assert fake.documents == []  # nothing was sent to the spooler


def test_windows_without_printers_explains_what_to_do(windows_spooler):
    windows_spooler(names=[], default=None)
    ok, status, error, _used = print_service._send_raw("", b"x")
    assert ok is False
    assert status == "pending"
    assert "USB" in error and "драйвер" in error


def test_windows_without_default_explains_what_to_do(windows_spooler):
    windows_spooler(names=["XP-58C"], default=None)
    ok, status, error, _used = print_service._send_raw("", b"x")
    assert ok is False
    assert status == "pending"
    assert "по умолчанию" in error


def test_windows_paper_out_status_is_reported(windows_spooler):
    windows_spooler(names=["XP-58C"], default="XP-58C", status=0x00000010)
    ok, status, error, _used = print_service._send_raw("", b"x")
    assert (ok, status) == (False, "failed")
    assert "нет бумаги" in error.lower()
