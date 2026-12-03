# Stage 2 — Independent Verification Report

Date: 2026-12-02
Scope: security and financial-integrity claims from `docs/PROJECT_AUDIT.md`, plus the
frontend test infrastructure, real-browser UI inspection and Stage 3 preparation.
Method: code inspection, API calls against a throw-away backend, pytest, Vitest/RTL,
Playwright against the real FastAPI server, and screenshots at four viewports.

Everything below was run locally on this checkout. Nothing in this report depends on
the previous completion report.

**Verdict (at verification time):** 7 of the 11 claims were fully verified. Claim 2 is
blocked by the missing cashier role (V-04); claims 4, 6 and 7 had gaps (V-10, V-11).
The most important result was **V-10 (Critical): two concurrent payments with different
UUIDs can both be accepted and overpay the order**, so Stage 2 was **not** ready to be
marked complete and Stage 3 was blocked.

> **Stage 2.1 update (2026-12-02):** V-10, V-11, V-12 and V-06 are now **fixed and
> regression-tested**. See §8 for the root cause, transaction strategy, tests and
> before/after evidence. The claim table and §2 preserve the state at verification
> time; the status column and §8 reflect the remediation. Stage 3 is unblocked.

## 1. Claim-by-claim result

| # | Claim | Result | Evidence |
|---|---|---|---|
| 1 | Session authentication on every business endpoint | **Verified** | All business routers (`tables`, `orders`, `catalog`, `cash`, `inventory`, `expenses`, `reports`, `owner`, `settings`, `telegram`, `backups`) carry `require_token` + `require_cafe_owner`; admin has its own `require_admin`. API tests cover no-token 401 and admin 403. |
| 2 | Role permissions, cashier vs cafe_owner | **Partially verified — role does not exist** | `ROLES = ("admin", "cafe_owner")`; there is no `cashier` role. Owner can use POS, admin receives 403 (`test_stage2_security`, E2E “admin session cannot use the POS surface”). Cashier-specific access cannot be tested because it is unimplemented — see defect V-04. |
| 3 | Audit actor attribution for financial operations | **Verified** | 34 `audit_service.record(...)` call sites inspected; all financial call sites pass `actor=user.username` (orders/payments/cash/expenses/inventory/settings/backups). Ledger rows use the same actor. no-token paths never reach a mutation. |
| 4 | Payment UUID idempotency, repeated and concurrent | **Verified after Stage 2.1 fix** | At verification time, a 6-request replay with the **same** UUID was safe, but two **different** UUIDs both passed the `outstanding_minor` check: 13/15 probe orders ended overpaid (V-10). `pay()` now reserves the balance with an atomic conditional `UPDATE … WHERE outstanding_minor >= amount`, re-checks the ledger and keeps the unique-UUID insert. Evidence: 20/20 forced races returned one 201 + one 409, 0 overpaid, contiguous receipts; an 8-way same-UUID burst created one payment, one receipt, one cash movement and one audit row (§8). |
| 5 | Server-side cash change | **Verified** | `received_minor` is accepted, `change_minor` is computed by the server; existing test asserts 2500 tendered → 500 change; non-cash change and under-tender are rejected. Frontend payload test asserts no client `change_minor` is sent. |
| 6 | Discount PIN verification | **Verified after Stage 2.1 fix** | Backend rejects missing/wrong PIN with 403 `DISCOUNT_PIN_REQUIRED` / `INVALID_DISCOUNT_PIN`; E2E enters a wrong PIN (error toast), then the correct PIN and observes the 100-minor discount. At verification time settings accepted a PIN outside 4–12 characters, which `DiscountIn` then rejected (V-11). One shared `validate_discount_pin` policy now applies to save and use, with boundary, trim, clear and legacy-config tests (§8). |
| 7 | Settings allow-list | **Verified after Stage 2.1 fix** | Unknown keys and `pin_hash` are rejected with 422; `pin` is hashed, never returned, and now validated to 4–12 characters before hashing. The stored length is kept internally (`pin_length`, never exposed) so a legacy PIN written without it is reported as `pin_needs_reset` while the old hash still verifies (§8). |
| 8 | Login lockout | **Verified with a caveat** | Consecutive failures return 429 `TOO_MANY_ATTEMPTS` and survive transaction rollback. The counter is global, so an attacker can lock the till for everyone (denial of service); this is recorded as an open design choice, not changed silently. |
| 9 | Global 401 handling | **Verified** | Vitest: 401 clears the token and calls the handler once, and a wrong PIN does **not** clear the session. E2E: an expired token reload returns to `/login` with “Sessiya muddati tugagan — qayta kiring.” |
| 10 | Toast queue, dedupe, timers, accessibility | **Verified** | 6 Vitest tests: max 3 visible + FIFO queue, dedupe `×2`, 3 s/6 s lifetimes, hover pause/resume, unmount clears timers, `role=status`/`role=alert`. |
| 11 | Connection status and real health checks | **Verified** | 3 Vitest tests: initial online, failure → offline, retry → online, non-`ok` body → offline. Sidebar shows the real shifted status during browser runs. |

## 2. Defects found by this verification

| ID | Severity | Status | Defect | Evidence / fix |
|---|---|---|---|---|
| V-01 | High | **Fixed** | Concurrent replay of one payment UUID could return 500s. `counters.next_value()` read-then-inserted the receipt row, racing on `counters.name`, and the payment path checked-then-inserted before relying on the unique index. | Real server, 4 parallel requests: `[201, 500, 500, 500]`, one payment. Replaced the counter with an atomic SQLite upsert + `RETURNING`, and the payment insert with `ON CONFLICT DO NOTHING` + fetch-or-return. Re-run: six 201s, one payment, one receipt, one movement. `backend/tests/api/test_stage2_security.py`. |
| V-02 | High | **Fixed** | `GET /orders?status=active` returned 500 whenever an order had a payment (the POS page was broken). `list_orders` iterated `session.scalars(stmt)` while `_order_query()` joined payment/refund collections, so SQLAlchemy demanded `unique()`. | Found as two console 500s while capturing screenshots. Added `.unique()` and `test_active_order_list_with_payments_has_no_duplicate_rows`; UI run after the fix has zero console errors. |
| V-03 | Medium | **Fixed** | Disabled accounts returned 403 `ACCOUNT_INACTIVE` while unknown PINs returned 401 `INVALID_PIN`, revealing that a PIN belongs to an existing account. | Login now returns the same 401 `INVALID_PIN` for both; `test_auth.py` updated. |
| V-04 | High | **Open — needs a decision** | There is no `cashier` role, although the task and business rules assume cashier vs owner permissions. | Not added silently: role schema, seed/default cashier, route policy, audit identity and tests are a product decision (`OPEN_QUESTIONS` #7). |
| V-05 | Low | Open | `payments.uuid` accepts any 1–36 character string, not a UUID. Uniqueness prevents duplicate money for the **same** key, but malformed keys are accepted; distinct keys are now protected by the balance guard (V-10 fix). | `schemas.py` `PaymentIn`; no test asserts UUID format. |
| V-06 | Low | **Fixed (Stage 2.1)** | A replay that loses the insert race consumed a receipt counter value, leaving gaps in receipt numbers. | Counter allocation now happens after the balance reservation and the same-UUID re-check, inside the request transaction: an 8-way same-UUID burst advanced the counter by exactly 1 and returned one receipt (§8). The separate receipt-numbering policy for failed prints remains `OPEN_QUESTIONS` #4. |
| V-07 | Low | Open | Reports render a minus sign on zero amounts (`−0`) for discounts, COGS and expenses. | Visible in `docs/screenshots/verification/1366x768/14-reports.png`. |
| V-08 | Low | Open | Product-search placeholder is clipped at 1280×720 (“Mahsulot qidirish… (mas”). | `04-product-selection.png`; input `maxWidth: 420` with the category tabs beside it. |
| V-09 | Medium | Open | Dialogs do not trap focus. After the amount field, the two footer buttons and one Tab, focus leaves the modal and reaches the sidebar links. Focus is not restored to the trigger on close. | Browser check: 14 Tab presses recorded 11 focus targets outside `.modal`; Escape closes but focus behaviour is incomplete. Planned in Stage 3 (focus trap + restore). |
| **V-10** | **Critical** | **Fixed (Stage 2.1)** | **Concurrent payments with different idempotency UUIDs overpaid the order.** `pay()` read `order.outstanding_minor`, checked `amount_minor ≤ outstanding`, then inserted; two requests could both read the same outstanding value before either committed. Both payments were accepted and the cash register received both amounts. | Original evidence: real server, 15 orders, 2 simultaneous full payments with distinct UUIDs; **13/15 returned `(201, 201)` and ended overpaid** (total 10 000, `paid_minor` 20 000). Fix: the order balance is reserved by an atomic conditional `UPDATE … WHERE outstanding_minor >= amount`, the order is re-read and the ledger is re-checked inside the transaction, and the payment insert remains unique-UUID. Post-fix evidence: **20/20 forced races → one 201 + one 409, 0 overpaid**, 1 payment, 1 cash movement, 1 audit row each (§8). |
| **V-11** | **Medium** | **Fixed (Stage 2.1)** | **A discount PIN outside 4–12 characters could be saved but never used.** `settings_service.set_section` popped `pin` before validation and hashed any string; `DiscountIn.pin` enforced `min_length=4, max_length=12`. | Original evidence: `PUT /settings/pos {"pin":"a"}` → 200, then every discount attempt failed (422 for the short PIN, 403 for others); a 40-character PIN was also accepted. Fix: `validate_discount_pin` is the single policy for settings writes and `DiscountIn`; whitespace is trimmed, empty clears, whitespace-only is rejected, and `pin_length` is stored internally (never returned) to flag legacy PINs. Boundary/trim/clear/legacy tests in `tests/api/test_stage21_pin_and_audit.py` (§8). |
| **V-12** | **Medium** | **Fixed (Stage 2.1)** | **An idempotent payment replay wrote a second `payment.received` audit row.** `pay()` returned the stored payment early, but the router called `audit_service.record("payment.received", ...)` unconditionally. | Original evidence: 1 payment + 2 replays → 3 audit rows, 1 payment, same receipt. Fix: `pay()` returns `created=False` for every replay and the router records the financial event only when a new payment row was inserted; the payload now also carries `payment_uuid` for attribution. Tests assert one audit row and the original receipt for sequential and concurrent replay (§8). |
| **V-13** | **Medium** | **Open** | **Advertised keyboard shortcuts are decorative.** The UI renders `F2 Qidiruv` (product selection), `F9 Tasdiqlash` / `F9 To‘lov` (checkout/order) and `+ Qo‘shish` (order), but there is no `keydown` handler for them anywhere. Only login digits/Enter/Backspace/Escape, Enter on a table card, and Escape on a modal work. | Code search: the only `keydown` listeners are `Login.tsx`, `ui.tsx` (Escape) and `Tables.tsx` (Enter). No `F2`, `F9` or `+` handling exists; the hints at `ProductSelection.tsx:112`, `Checkout.tsx:252`, `TableOrder.tsx:313` are therefore misleading. |
| **V-14** | **High** | **Fixed (Stage 2.1)** | **The request transaction was committed in dependency teardown, after the response was sent.** A client could receive `201` and immediately send a follow-up request that did not see the new row; under load this produced intermittent `404 Buyurtma topilmadi` when creating an order and adding its first item. | Found while stress-running the new real-server concurrency suite (1 failure in 4 full-file runs). Fix: `get_session` registers the session on `request.state` and a response-boundary middleware commits it before headers are sent; errors still roll back in teardown. Deterministic ASGI tests assert the row is visible on a **separate connection at `http.response.start`**; they fail without the middleware (`rows: 0 != 1`) and pass with it (§8.7). |

No missing audit actors, no auth bypass and no client-trusted change were found.
Same-UUID payment replay is safe. The **distinct-UUID concurrent overpayment (V-10)
was a real duplicate-money defect** and contradicted the previous “no duplicate
payments” conclusion; it was fixed in Stage 2.1 (§8). Stress-testing that fix also
exposed and closed the late-commit read-after-write race (V-14, §8.7). V-13
(decorative shortcuts) remains open for Stage 3.

## 3. Frontend automated testing (new)

Stack installed in `desktop/`: Vitest 3 + jsdom + React Testing Library + jest-dom,
Playwright 1.65 with the installed Chrome channel.

| File | Tests | What it proves |
|---|---|---|
| `src/lib/toast.test.tsx` | 6 | max 3 + FIFO queue, dedupe counter, 3 s/6 s timers, hover pause, timer cleanup, ARIA roles |
| `src/lib/connection.test.tsx` | 3 | online after health, offline after failure, recovery on refresh, non-ok status |
| `src/lib/api.test.ts` | 5 | 401 clears session/handler, login 401 is not treated as expiry, payment payload has UUID/received and no change, discount PIN optional, request IDs unique |
| `src/components/ErrorBoundary.test.tsx` | 2 | error UI, retry re-renders children, full-reload action |
| `e2e/pos.spec.ts` | 5 | **real backend**: owner login → shift → table → product → cart → payment → receipt → logout; repeat payment API; discount PIN (wrong then right); admin denial; expired session |

The E2E suite starts a temporary backend on `:8011` with a fresh database and Vite
on `:5174` (proxy target switched with `CAFEPOS_API_TARGET`). No backend mock is
used for the critical workflows.

Requirement coverage:

| Required area | Evidence |
|---|---|
| Login / logout | E2E flow 1: real PIN login, full sale, “Chiqish” returns to `/login` |
| Expired session / 401 | `api.test.ts` (401 clears token once, `INVALID_PIN` does not) + E2E expired-token reload with notice |
| Owner vs cashier permissions | E2E admin session is denied the POS surface; cashier role does not exist (V-04), so cashier-specific access is untestable |
| Product / cart | E2E flow 1: table → product selection → cart total → checkout |
| Payment submit / repeat | E2E replay test (one payment, one receipt, one cash movement) + `api.test.ts` payload assertions |
| Discount PIN | E2E wrong PIN → error, correct PIN → 100-minor discount; backend 403 codes |
| Toast max-3 / dedupe / FIFO | `toast.test.tsx` (6 tests) |
| Offline / online | `connection.test.tsx` (3 tests) + real sidebar status in screenshots |
| Error-boundary recovery | `ErrorBoundary.test.tsx` (retry + reload) |

Commands and results:

```text
cd backend && PYTHONPATH=. .venv/bin/pytest        → 80 passed, 1 warning
cd backend && .venv/bin/ruff check app tests alembic → All checks passed
cd desktop && npx tsc --noEmit                     → 0 errors
cd desktop && npm test                             → 4 files, 16 tests passed
cd desktop && npm run e2e                          → 5 passed (real backend, Chrome)
cd desktop && npm run build                        → 415.33 kB JS / 118.80 kB gzip, CSS 18.58 kB
```

## 4. UI inspection

Script: `desktop/scripts/verify-ui.mjs` (seeds a throw-away backend on `:8012`, captures
every route at 1280×720, 1366×768, 1440×900 and 1920×1080, then checks overflow,
dialog bounds, Escape and toast overlap).

- 73 screenshots in `docs/screenshots/verification/<width>x<height>/`; raw report in
  `docs/screenshots/verification/ui-report.json`.
- **No horizontal overflow** and **no element outside the viewport** on any of the 16
  screens at any of the four sizes.
- **No browser console errors** in any viewport after V-02 was fixed.
- The discount dialog is 560×415, fits fully at 1280×720, and Escape closes it.
- A real error toast during checkout is visible and overlaps **zero** buttons/links/inputs
  (`18-toast-over-controls.png`).
- Two tabs from the login page land on a keypad button with a visible focus outline.
- The displayed `F2` / `F9` / `+` hints are **not wired** to any handler (V-13); the
  current keyboard support is limited to login digits, Enter on a table card and
  Escape on a dialog.
- Known visual issues from the inspection: `−0` in reports (V-07), clipped search
  placeholder (V-08), focus escaping dialogs (V-09), and the 10.5 px “Kafe egasi” role
  label (readability note for Stage 3).
- Additional presentation issues visible in the fresh screenshots (not security bugs):
  the POS hub renders a developer-facing source line (“Manba: GET
  /api/v1/orders?status=active …”), the table-order header shows a disabled
  “Oldindan hisob (Phase 9)” control, product/line prices omit the `so‘m` unit while
  totals include it, and the open-order age is a rounded “1 daq” rather than a live
  elapsed value. These are Stage 3 cleanup items.
- Re-ran `node scripts/verify-ui.mjs` on 2026-12-02 after the code review: same result —
  4 viewports × 16 screens + dialog + toast, **0 horizontal overflow, 0 console
  errors**, dialog 560×415 fits at 1280×720, Escape closes it, toast overlaps zero
  controls. The only automated text-size hit is the 10.5 px role label.
- Empty/loading states were present in the captured screens (e.g. POS/report empty
  states during early passes, disabled shift-close action when the count is empty);
  a full state-by-state audit of every empty state was not performed.

The UI was viewed through these screenshots; no claim is made beyond what they show.

## 5. Residual risks / not verified

- **V-10 is fixed and regression-tested.** The Stage 2 matrix only exercised
  same-UUID replay; Stage 2.1 added real-server races with distinct UUIDs, partial vs
  full, three-way, same-UUID bursts and forced contention. The implementation uses an
  atomic conditional `UPDATE` plus a ledger re-check (§8). PostgreSQL behaviour is
  reasoned from READ COMMITTED but was not executed here.
- Cashier permissions cannot be verified while the role does not exist (V-04).
- The global login lockout is a denial-of-service vector by design (D-028); not changed.
- Concurrent payment correctness was exercised on SQLite only; PostgreSQL/Tauri
  packaging behaviour is out of scope.
- V-06's implementation gap is fixed; the **receipt-numbering policy** for failed
  prints/refunds remains `OPEN_QUESTIONS` #4.
- Discount PIN provisioning (V-11) and replay audit duplication (V-12) are fixed; the
  broader PIN charset/numeric policy can still be decided with the cashier-role work.
- Playwright uses the installed Chrome channel and a temp DB; no Windows CI run exists.
- No automated visual-regression baseline yet; Stage 3 will need one.

## 6. Deliverable map

| Deliverable | Location |
|---|---|
| Verification report | this file |
| New defects | §2 above |
| Frontend test infrastructure | `desktop/vitest.config.ts`, `desktop/src/test/setup.ts`, `desktop/playwright.config.ts`, `desktop/e2e/` |
| Test results | §3 above |
| UI screenshots | `docs/screenshots/verification/` |
| Stage 3 plan | `docs/STAGE3_PLAN.md` |
| Updated board/status | `TASKS.md`, `PROJECT_STATUS.md`, `CHANGELOG.md`, `DECISIONS.md` |

## 7. Reproduction notes (new defects)

All probes ran against a throw-away backend (`CAFEPOS_DATA_DIR=$(mktemp -d)/data`,
`uvicorn app.main:app`), a seeded product with `selling_price_minor = 10000`, and the
seeded cash method. Two `httpx` clients posted simultaneously with
`ThreadPoolExecutor`.

- **V-10:** for 15 fresh orders, both clients sent a **different** UUID and the full
  `amount_minor = 10000`. Result: 13 × `(201, 201)`, 2 × `(201, 409)`; 13 orders had
  `paid_minor = 20000 > total_minor = 10000` and two `payment` cash movements.
- **V-06:** 8 clients used a barrier and the **same** UUID. All returned 201 and the
  same receipt, but the next order received receipt `R+8` (gap 7), proving the counter
  is consumed before the `ON CONFLICT` backstop.
- **V-11:** `PUT /settings/pos {"pin":"a"}` → 200; discount with `"a"` → 422
  (`min_length 4`), with `"aaaa"` → 403. `{"pin":"<40 chars>"}` → 200.
- **V-12:** one payment plus two sequential replays → three `payment.received` audit
  rows (`GET /audit?action=payment.received`), one payment, identical receipt number.

The existing suite does not catch any of these; the E2E replay test only asserts
payment/receipt/cash counts for a **sequential same-UUID** replay.

## 8. Stage 2.1 remediation (2026-12-02)

Status: **V-10, V-11, V-12, V-06 and V-14 fixed and verified.** V-13 remains open.

### 8.1 Root cause

`order_service.pay()` read `order.outstanding_minor`, compared the requested amount,
and only then inserted the payment. The write transaction effectively began at
`counters.next_value()`, after both requests had already passed the check. SQLite's
single-writer rule serialized the inserts but not the check-then-insert sequence, so
two distinct UUIDs could each spend the same balance.

### 8.2 Implementation

- **V-10:** the balance is reserved with one atomic conditional statement:
  `UPDATE orders SET outstanding_minor = outstanding_minor - :amount WHERE id = :id AND status IN (...) AND outstanding_minor >= :amount`.
  `rowcount == 0` means another request won; the order and ledger are re-read and the
  request returns `OUTSTANDING_EXCEEDED` (or the stored payment for a same-UUID replay).
  After the reservation the order and the payment ledger are re-read; a mismatch raises
  and the request transaction rolls back. The payment insert keeps
  `ON CONFLICT (uuid) DO NOTHING`; a mismatched reuse is a 409.
- **V-06:** the receipt counter is allocated only after the reservation and the
  same-UUID re-check. A replay never reaches the counter; a failed insert/ledger write
  rolls the counter back with the request transaction.
- **V-12:** `pay()` returns a `created` flag; the router records `payment.received`
  only when `created` is true. The payload includes `payment_uuid`.
- **V-11:** `app/core/security.py` owns `DISCOUNT_PIN_MIN_LENGTH`,
  `DISCOUNT_PIN_MAX_LENGTH` and `validate_discount_pin`; `settings_service` and
  `DiscountIn` both use it. Empty clears; whitespace-only is rejected; the stored
  `pin_length` is internal and never exposed. A legacy PIN without `pin_length` is
  reported as `pin_needs_reset` but still verifies, so an owner is not locked out.

### 8.3 Database guarantees

- **SQLite (current):** WAL, `busy_timeout=5000`, one writer. The conditional UPDATE
  takes the write lock; a second writer waits, then re-evaluates the predicate against
  the committed row. Only one request can reserve the same balance.
- **PostgreSQL (future deployment):** under READ COMMITTED the UPDATE locks the order
  row and re-evaluates the `WHERE` clause after the wait. The same predicate is valid.
  `counters.next_value` uses the PostgreSQL upsert + `RETURNING`. No Python mutex is
  used.
- The counter and the payment insert share the request transaction; `get_session`
  commits once on success and rolls back on any exception.

### 8.4 Files changed

- `backend/app/services/order_service.py` — `pay()` rewrite,
  `_outstanding_from_ledger`, `_insert_payment`, `_ensure_payment_matches`.
- `backend/app/api/v1/orders.py` — audit only when `created`.
- `backend/app/services/settings_service.py` — shared PIN policy, `pin_length`,
  `pin_needs_reset`.
- `backend/app/core/security.py` — `validate_discount_pin` + constants.
- `backend/app/schemas/schemas.py` — `DiscountIn.pin` uses the shared bounds.
- `backend/app/db/counters.py` — SQLite/PostgreSQL upserts + row-lock fallback.
- `backend/app/db/session.py` — register the request session on `request.state`.
- `backend/app/db/transactions.py` (new) — commit before the response is sent.
- `backend/app/main.py` — install the boundary-commit middleware.
- `backend/tests/api/test_stage21_pin_and_audit.py` (new, 10 tests).
- `backend/tests/api/test_commit_boundary.py` (new, 2 tests).
- `backend/tests/integration/test_payment_concurrency.py` (new, 9 tests, real uvicorn).

### 8.5 Tests and repetition

- Real-server suite (`tests/integration/test_payment_concurrency.py`):
  - 20 natural two-distinct-UUID races; 10 forced-contention races (both requests read
    before either writes, using a held SQLite write lock); 15 partial-vs-full; 15
    three-way; 10 same-UUID 8-way bursts; 10 insufficient-balance races; 5 concurrent
    orders for receipt contiguity; same-UUID-on-two-orders conflict; negative-stock
    rollback.
  - The forced-contention test fails on check-then-insert logic (`[201, 201]`, paid
    20 000) and passes on the fix (`[201, 409]`, paid 10 000). This was confirmed by
    temporarily removing the conditional predicate and the post-reservation re-check.
- Sequential suite: PIN boundaries (4/12 accepted, 3/13/40 rejected), whitespace-only
  rejected, trim, clear, secret redaction, legacy config, round-trip save→authorize,
  replay audit-once and counter-once.
- Commit-boundary suite (`tests/api/test_commit_boundary.py`): drives the ASGI app and
  reads the DB from a **separate connection at `http.response.start`**; success must be
  visible there, an error response must have rolled back. Fails with `rows: 0 != 1`
  when the middleware is removed.
- Stability: before the commit-boundary fix, **1 of 4** full runs of the real-server
  concurrency file hit the intermittent create-then-add-item 404. After the fix,
  **15 + 10 consecutive full runs** of that file passed.

### 8.6 Results (fresh, 2026-12-02)

| Check | Result |
|---|---|
| `PYTHONPATH=. .venv/bin/pytest` | **101 passed**, 1 warning |
| `ruff check app tests alembic` | All checks passed |
| `alembic upgrade head` + `alembic check` | head `c3d8e5f1a920`; “No new upgrade operations detected” |
| `npx tsc --noEmit` | 0 errors |
| `npm test` | 4 files, **16 passed** |
| `npm run e2e` (real backend) | **5 passed** |
| `npm run build` | 415.33 kB / **118.80 kB gzip**, CSS 18.58 kB |

Final evidence probe (20 races + 8-way burst):

- 20/20 two-distinct-UUID races → `(201, 409)`; **0** overpaid; receipts contiguous;
  **0** orders with an audit/payment mismatch.
- 8 concurrent same-UUID requests → eight 201s, one distinct receipt, **1** payment,
  counter delta **1**, **1** audit row.

Before/after: the original 15-order probe produced 13 overpaid orders and two cash
movements each; the fixed probe produces 0 overpaid orders, one payment, one cash
movement and one receipt per order.

### 8.7 Additional defect found while stress-testing (V-14)

The new real-server suite intermittently failed while *creating* a test order:
`POST /tables/{id}/orders` returned 201, then `POST /orders/{id}/items` returned
`404 Buyurtma topilmadi`. It reproduced once in four full-file runs and was not a
payment-logic failure.

- **Root cause:** `get_session()` committed in its `finally`/teardown block. FastAPI
  runs dependency teardown **after** the response has been sent, so the client could
  issue the next request on another pool connection before the order row was
  committed. The POST genuinely succeeded a moment later; the follow-up just could not
  see it yet.
- **Fix:** `get_session` stores the session on `request.state.db_session`, and
  `app/db/transactions.py` installs a response-boundary middleware that commits a
  successful (<400) response before its headers are sent. Error responses are not
  committed; the dependency teardown still rolls them back. This is not a sleep or a
  retry — it removes the observation window.
- **Regression:** `tests/api/test_commit_boundary.py` drives the ASGI app and opens a
  separate SQLite connection at `http.response.start`. On the old behaviour the row is
  absent (`rows: 0`); with the middleware it is present (`rows: 1`). The error test
  confirms a 409 leaves no row. The mutation (removing the middleware) was run and
  fails exactly that assertion.
- **Scope:** all write endpoints share `get_session`, so the fix covers orders,
  payments, cash, inventory, settings and audit, not only the test helper.

### 8.8 Remaining limitations

- PostgreSQL execution was not run here; the strategy is documented but needs a CI job
  when a PostgreSQL deployment exists.
- The conditional UPDATE assumes READ COMMITTED; a SERIALIZABLE deployment should be
  re-tested.
- Receipt gaps for failed prints/refunds are still a policy decision
  (`OPEN_QUESTIONS` #4); failed payments roll the counter back.
- The frontend still sends a client-generated UUID (unchanged); the backend treats it
  as an idempotency key, not a validated UUID (V-05).
- V-13 (F2/F9/+ hints) remains open for Stage 3.
- The response-boundary commit is covered by deterministic ASGI tests; if the FastAPI
  response lifecycle changes, `tests/api/test_commit_boundary.py` must stay green.
