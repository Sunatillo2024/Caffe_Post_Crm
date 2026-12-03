"""Real-server concurrency regressions for payment integrity (V-06/V-10/V-12).

`TestClient` serialises requests, so the race that V-10 describes cannot be
observed there. This module starts a real `uvicorn` sidecar against a throw-away
SQLite database and drives it with independent `httpx` clients from several
threads.

Assertions read the database directly (order totals, payments, cash movements,
receipt counter, audit log) so a passing HTTP status is never taken as proof of
a correct ledger.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[2]
TOKEN = "test-token"
OWNER_PIN = "1010"


# --------------------------------------------------------------------------
# real server fixture
# --------------------------------------------------------------------------


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="module")
def server():
    tmp = Path(tempfile.mkdtemp(prefix="cafepos-concurrency-"))
    log_path = tmp / "server.log"
    env = os.environ.copy()
    env.update(
        {
            "CAFEPOS_DATA_DIR": str(tmp / "data"),
            "CAFEPOS_LOG_DIR": str(tmp / "logs"),
            "CAFEPOS_API_TOKEN": TOKEN,
        }
    )
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    with log_path.open("wb") as log:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--log-level",
                "warning",
            ],
            cwd=str(BACKEND_ROOT),
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError(
                    "server exited during startup:\n" + log_path.read_text(errors="replace")
                )
            try:
                if httpx.get(f"{base}/openapi.json", timeout=0.5).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.1)
        else:
            raise RuntimeError(
                "server did not become ready:\n" + log_path.read_text(errors="replace")
            )
        yield SimpleNamespace(base=base, db_path=tmp / "data" / "cafepos.db")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:  # pragma: no cover - defensive
            proc.kill()
            proc.wait(timeout=5)
        shutil.rmtree(tmp, ignore_errors=True)


def _client(base: str, token: str | None = None) -> httpx.Client:
    headers = {"X-CafePOS-Token": TOKEN}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return httpx.Client(base_url=base, headers=headers, timeout=30)


@pytest.fixture(scope="module")
def ctx(server):
    client = _client(server.base)
    login = client.post("/api/v1/auth/login", json={"pin": OWNER_PIN})
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"

    shift = client.post("/api/v1/cash-shifts/open", json={"opening_balance_minor": 0})
    assert shift.status_code in (201, 409), shift.text

    product = client.post(
        "/api/v1/products",
        json={
            "name": "Concurrency choy",
            "selling_price_minor": 10_000,
            "stock_mode": "none",
        },
    )
    assert product.status_code == 201, product.text
    method = next(
        m for m in client.get("/api/v1/payment-methods").json() if m["kind"] == "cash"
    )
    tables = client.get("/api/v1/tables").json()
    assert len(tables) >= 5
    ctx = SimpleNamespace(
        server=server,
        client=client,
        token=token,
        product=product.json(),
        method=method,
        tables=tables,
    )
    try:
        yield ctx
    finally:
        client.close()


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------


def _pay(client: httpx.Client, order_id: int, uuid: str, amount: int, method_id: int):
    return client.post(
        f"/api/v1/orders/{order_id}/payments",
        json={"uuid": uuid, "method_id": method_id, "amount_minor": amount},
    )


def _pay_job(order_id: int, uuid: str, amount: int, method_id: int):
    """Bind the request arguments outside the worker thread (no late binding)."""

    def job(client: httpx.Client):
        return _pay(client, order_id, uuid, amount, method_id)

    return job


def _new_order(ctx, table_id: int | None = None) -> dict:
    table = table_id if table_id is not None else ctx.tables[0]["id"]
    opened = ctx.client.post(f"/api/v1/tables/{table}/orders")
    assert opened.status_code == 201, opened.text
    order = opened.json()
    added = ctx.client.post(
        f"/api/v1/orders/{order['id']}/items",
        json={"product_id": ctx.product["id"]},
    )
    assert added.status_code == 200, added.text
    return added.json()


def _race(ctx, jobs):
    """Run `jobs` (callables taking a client) as simultaneously as possible."""
    barrier = threading.Barrier(len(jobs))

    def run(job):
        client = _client(ctx.server.base, ctx.token)
        try:
            barrier.wait(timeout=10)
            return job(client)
        finally:
            client.close()

    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        return list(pool.map(run, jobs))


def _race_under_write_lock(ctx, jobs):
    """Force the V-10 interleaving: both requests read before either writes.

    SQLite in WAL mode lets readers proceed while a writer holds the write
    lock. Holding `BEGIN IMMEDIATE` therefore lets every request load the order
    and pass its in-memory check; releasing the lock makes their conditional
    UPDATEs compete for the same balance. This is the exact window the
    check-then-insert code lost, without adding a sleep inside the app.
    """
    locker = sqlite3.connect(
        str(ctx.server.db_path), timeout=10, isolation_level=None
    )
    locker.execute("PRAGMA busy_timeout=10000")
    locker.execute("BEGIN IMMEDIATE")
    barrier = threading.Barrier(len(jobs))

    def run(job):
        client = _client(ctx.server.base, ctx.token)
        try:
            barrier.wait(timeout=10)
            return job(client)
        finally:
            client.close()

    pool = ThreadPoolExecutor(max_workers=len(jobs))
    futures = [pool.submit(run, job) for job in jobs]
    try:
        # Give both requests time to read the order and block on the lock.
        time.sleep(0.4)
    finally:
        locker.execute("COMMIT")
        locker.close()
    try:
        return [future.result(timeout=30) for future in futures]
    finally:
        pool.shutdown(wait=True)


def _query(ctx, sql: str, params: tuple = ()):
    connection = sqlite3.connect(str(ctx.server.db_path), timeout=10)
    try:
        return connection.execute(sql, params).fetchall()
    finally:
        connection.close()


def _counter(ctx) -> int:
    rows = _query(ctx, "SELECT value FROM counters WHERE name = 'receipt'")
    return int(rows[0][0]) if rows else 0


def _payment_rows(ctx, order_id: int):
    return _query(
        ctx,
        "SELECT uuid, amount_minor, receipt_number FROM payments "
        "WHERE order_id = ? ORDER BY id",
        (order_id,),
    )


def _cash_movement_count(ctx, order_id: int) -> int:
    rows = _query(
        ctx,
        "SELECT COUNT(*) FROM cash_movements WHERE type = 'payment' "
        "AND payment_id IN (SELECT id FROM payments WHERE order_id = ?)",
        (order_id,),
    )
    return int(rows[0][0])


def _audit_rows(ctx, order_id: int):
    return _query(
        ctx,
        "SELECT actor, payload_json FROM audit_log "
        "WHERE action = 'payment.received' AND entity_id = ?",
        (str(order_id),),
    )


def _settle(ctx, order_id: int) -> None:
    """Close an order left open by a losing race so the table can be reused."""
    detail = ctx.client.get(f"/api/v1/orders/{order_id}").json()
    if detail["status"] in ("open", "awaiting_payment") and detail["outstanding_minor"] > 0:
        response = _pay(
            ctx.client,
            order_id,
            f"settle-{order_id}-{time.time_ns()}",
            detail["outstanding_minor"],
            ctx.method["id"],
        )
        assert response.status_code == 201, response.text


# --------------------------------------------------------------------------
# V-10: distinct UUIDs cannot spend the same balance twice
# --------------------------------------------------------------------------


def test_two_distinct_full_payments_only_one_wins(ctx):
    for attempt in range(20):
        order = _new_order(ctx)
        order_id = order["id"]
        before = _counter(ctx)
        first = f"race-a-{attempt}-{time.time_ns()}"
        second = f"race-b-{attempt}-{time.time_ns()}"
        responses = _race(
            ctx,
            [
                _pay_job(order_id, first, 10_000, ctx.method["id"]),
                _pay_job(order_id, second, 10_000, ctx.method["id"]),
            ],
        )
        statuses = sorted(r.status_code for r in responses)
        assert statuses == [201, 409], (
            attempt,
            [r.text for r in responses],
        )
        loser = next(r for r in responses if r.status_code == 409)
        assert loser.json()["code"] in {"OUTSTANDING_EXCEEDED", "ORDER_NOT_PAYABLE"}

        detail = ctx.client.get(f"/api/v1/orders/{order['id']}").json()
        assert detail["paid_minor"] == 10_000, (attempt, detail)
        assert detail["outstanding_minor"] == 0
        assert detail["status"] == "paid"

        rows = _payment_rows(ctx, order["id"])
        assert len(rows) == 1, (attempt, rows)
        assert rows[0][1] == 10_000
        assert _cash_movement_count(ctx, order["id"]) == 1
        assert _counter(ctx) == before + 1

        audits = _audit_rows(ctx, order["id"])
        assert len(audits) == 1, (attempt, audits)
        assert audits[0][0] == "owner"
        payload = json.loads(audits[0][1])
        assert payload["payment_uuid"] == rows[0][0]
        assert payload["receipt_number"] == rows[0][2]


def test_two_full_payments_with_forced_contention(ctx):
    """Deterministic V-10 window: both requests read the balance first."""
    for attempt in range(10):
        order = _new_order(ctx)
        order_id = order["id"]
        before = _counter(ctx)
        responses = _race_under_write_lock(
            ctx,
            [
                _pay_job(
                    order_id,
                    f"locked-a-{attempt}-{time.time_ns()}",
                    10_000,
                    ctx.method["id"],
                ),
                _pay_job(
                    order_id,
                    f"locked-b-{attempt}-{time.time_ns()}",
                    10_000,
                    ctx.method["id"],
                ),
            ],
        )
        assert sorted(r.status_code for r in responses) == [201, 409], (
            attempt,
            [r.text for r in responses],
        )
        detail = ctx.client.get(f"/api/v1/orders/{order_id}").json()
        assert detail["paid_minor"] == 10_000, (attempt, detail)
        assert detail["outstanding_minor"] == 0
        assert len(_payment_rows(ctx, order_id)) == 1
        assert _cash_movement_count(ctx, order_id) == 1
        assert _counter(ctx) == before + 1
        assert len(_audit_rows(ctx, order_id)) == 1


def test_partial_and_full_payment_race(ctx):
    for attempt in range(15):
        order = _new_order(ctx)
        order_id = order["id"]
        before = _counter(ctx)
        partial = f"partial-{attempt}-{time.time_ns()}"
        full = f"full-{attempt}-{time.time_ns()}"
        responses = _race(
            ctx,
            [
                _pay_job(order_id, partial, 4_000, ctx.method["id"]),
                _pay_job(order_id, full, 10_000, ctx.method["id"]),
            ],
        )
        statuses = sorted(r.status_code for r in responses)
        assert statuses == [201, 409], (attempt, [r.text for r in responses])
        assert _counter(ctx) == before + 1

        detail = ctx.client.get(f"/api/v1/orders/{order['id']}").json()
        rows = _payment_rows(ctx, order["id"])
        assert len(rows) == 1
        if responses[0].status_code == 201:
            # The partial payment won; the full one must not overdraw the rest.
            assert detail["paid_minor"] == 4_000
            assert detail["outstanding_minor"] == 6_000
            assert detail["status"] == "open"
        else:
            assert detail["paid_minor"] == 10_000
            assert detail["outstanding_minor"] == 0
            assert detail["status"] == "paid"
        assert _cash_movement_count(ctx, order["id"]) == 1
        _settle(ctx, order["id"])


def test_three_concurrent_full_payments(ctx):
    for attempt in range(15):
        order = _new_order(ctx)
        order_id = order["id"]
        before = _counter(ctx)
        jobs = [
            _pay_job(
                order_id,
                f"three-{attempt}-{k}-{time.time_ns()}",
                10_000,
                ctx.method["id"],
            )
            for k in range(3)
        ]
        responses = _race(ctx, jobs)
        statuses = sorted(r.status_code for r in responses)
        assert statuses == [201, 409, 409], (
            attempt,
            [r.text for r in responses],
        )
        detail = ctx.client.get(f"/api/v1/orders/{order['id']}").json()
        assert detail["paid_minor"] == 10_000
        assert detail["outstanding_minor"] == 0
        assert len(_payment_rows(ctx, order["id"])) == 1
        assert _cash_movement_count(ctx, order["id"]) == 1
        assert _counter(ctx) == before + 1


def test_same_uuid_burst_is_one_payment(ctx):
    for attempt in range(10):
        order = _new_order(ctx)
        order_id = order["id"]
        before = _counter(ctx)
        uuid = f"same-{attempt}-{time.time_ns()}"
        jobs = [_pay_job(order_id, uuid, 10_000, ctx.method["id"]) for _ in range(8)]
        responses = _race(ctx, jobs)
        assert all(r.status_code == 201 for r in responses), [
            r.text for r in responses
        ]
        receipts = {r.json()["receipt"]["receipt_number"] for r in responses}
        assert len(receipts) == 1

        rows = _payment_rows(ctx, order["id"])
        assert len(rows) == 1
        assert rows[0][0] == uuid
        assert _counter(ctx) == before + 1
        assert _cash_movement_count(ctx, order["id"]) == 1
        assert len(_audit_rows(ctx, order["id"])) == 1


def test_same_uuid_on_two_orders_conflicts(ctx):
    """A UUID identifies one payment globally; the loser must not be charged."""
    order_a = _new_order(ctx, ctx.tables[2]["id"])
    order_b = _new_order(ctx, ctx.tables[3]["id"])
    before = _counter(ctx)
    shared = f"shared-{time.time_ns()}"
    responses = _race(
        ctx,
        [
            _pay_job(order_a["id"], shared, 10_000, ctx.method["id"]),
            _pay_job(order_b["id"], shared, 10_000, ctx.method["id"]),
        ],
    )
    assert sorted(r.status_code for r in responses) == [201, 409], [
        r.text for r in responses
    ]
    loser = next(r for r in responses if r.status_code == 409)
    assert loser.json()["code"] == "IDEMPOTENCY_CONFLICT"

    winner_index = 0 if responses[0].status_code == 201 else 1
    winner, loser_order = (order_a, order_b) if winner_index == 0 else (order_b, order_a)

    assert _payment_rows(ctx, winner["id"])[0][0] == shared
    assert _payment_rows(ctx, loser_order["id"]) == []
    losing_detail = ctx.client.get(f"/api/v1/orders/{loser_order['id']}").json()
    assert losing_detail["paid_minor"] == 0
    assert losing_detail["outstanding_minor"] == 10_000
    assert losing_detail["status"] == "open"
    assert _counter(ctx) == before + 1
    assert len(_audit_rows(ctx, winner["id"])) == 1

    cancelled = ctx.client.post(
        f"/api/v1/orders/{loser_order['id']}/cancel", json={"reason": "Test cleanup"}
    )
    assert cancelled.status_code == 200, cancelled.text


def test_insufficient_remaining_balance_is_rejected(ctx):
    for attempt in range(10):
        order = _new_order(ctx)
        order_id = order["id"]
        first = _pay(
            ctx.client,
            order_id,
            f"eighty-{attempt}-{time.time_ns()}",
            8_000,
            ctx.method["id"],
        )
        assert first.status_code == 201, first.text
        before = _counter(ctx)

        responses = _race(
            ctx,
            [
                _pay_job(
                    order_id,
                    f"over-{attempt}-{k}-{time.time_ns()}",
                    5_000,
                    ctx.method["id"],
                )
                for k in range(2)
            ],
        )
        assert [r.status_code for r in responses] == [409, 409]
        assert all(r.json()["code"] == "OUTSTANDING_EXCEEDED" for r in responses)
        assert _counter(ctx) == before
        detail = ctx.client.get(f"/api/v1/orders/{order['id']}").json()
        assert detail["paid_minor"] == 8_000
        assert detail["outstanding_minor"] == 2_000
        assert len(_payment_rows(ctx, order["id"])) == 1
        _settle(ctx, order["id"])


def test_receipts_stay_contiguous_across_concurrent_orders(ctx):
    orders = [_new_order(ctx, ctx.tables[i]["id"]) for i in range(5)]
    before = _counter(ctx)
    jobs = [
        _pay_job(
            order["id"],
            f"contig-{k}-{time.time_ns()}",
            10_000,
            ctx.method["id"],
        )
        for k, order in enumerate(orders)
    ]
    responses = _race(ctx, jobs)
    assert all(r.status_code == 201 for r in responses), [r.text for r in responses]
    receipts = sorted(r.json()["receipt"]["receipt_number"] for r in responses)
    assert receipts == list(range(before + 1, before + 6))
    assert _counter(ctx) == before + 5


def test_ledger_failure_rolls_back_payment_and_counter(ctx):
    """A failure after the payment insert must undo payment, cash and counter."""
    table = ctx.tables[1]["id"]
    product = ctx.client.post(
        "/api/v1/products",
        json={
            "name": "Out of stock choy",
            "selling_price_minor": 10_000,
            "stock_mode": "simple",
        },
    )
    assert product.status_code == 201, product.text
    order = ctx.client.post(f"/api/v1/tables/{table}/orders").json()
    added = ctx.client.post(
        f"/api/v1/orders/{order['id']}/items",
        json={"product_id": product.json()["id"]},
    )
    assert added.status_code == 200, added.text

    before = _counter(ctx)
    response = _pay(
        ctx.client,
        order["id"],
        f"stock-fail-{time.time_ns()}",
        10_000,
        ctx.method["id"],
    )
    assert response.status_code == 409, response.text
    assert response.json()["code"] == "NEGATIVE_STOCK"

    detail = ctx.client.get(f"/api/v1/orders/{order['id']}").json()
    assert detail["status"] == "open"
    assert detail["paid_minor"] == 0
    assert detail["outstanding_minor"] == 10_000
    assert _payment_rows(ctx, order["id"]) == []
    assert _cash_movement_count(ctx, order["id"]) == 0
    assert _counter(ctx) == before
    assert _audit_rows(ctx, order["id"]) == []

    cancelled = ctx.client.post(
        f"/api/v1/orders/{order['id']}/cancel", json={"reason": "Test cleanup"}
    )
    assert cancelled.status_code == 200, cancelled.text


# --------------------------------------------------------------------------
# Refunds: two concurrent refunds cannot exceed captured-minus-refunded
# --------------------------------------------------------------------------


def _refund_job(order_id: int, uuid: str, amount: int):
    def job(client: httpx.Client):
        return client.post(
            f"/api/v1/orders/{order_id}/refunds",
            json={"uuid": uuid, "reason": "Concurrency refund", "amount_minor": amount},
        )

    return job


def test_two_concurrent_refunds_cannot_exceed_captured(ctx):
    order = _new_order(ctx)
    order_id = order["id"]
    paid = _pay(ctx.client, order_id, f"refund-sale-{time.time_ns()}", 10_000, ctx.method["id"])
    assert paid.status_code == 201, paid.text

    first = f"refund-a-{time.time_ns()}"
    second = f"refund-b-{time.time_ns()}"
    responses = _race_under_write_lock(
        ctx,
        [
            _refund_job(order_id, first, 6_000),
            _refund_job(order_id, second, 6_000),
        ],
    )
    statuses = sorted(r.status_code for r in responses)
    assert statuses == [201, 409], [r.text for r in responses]
    loser = next(r for r in responses if r.status_code == 409)
    assert loser.json()["code"] == "REFUND_EXCEEDED"

    total = _query(
        ctx,
        "SELECT COALESCE(SUM(total_minor), 0) FROM refunds WHERE order_id = ?",
        (order_id,),
    )[0][0]
    assert int(total) == 6_000, total

    # A further refund of the remaining 4 000 is still possible; more is not.
    remaining = _refund_job(order_id, f"refund-c-{time.time_ns()}", 4_000)(ctx.client)
    assert remaining.status_code == 201, remaining.text
    over = _refund_job(order_id, f"refund-d-{time.time_ns()}", 1)(ctx.client)
    assert over.status_code == 409, over.text
