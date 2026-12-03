# CafePOS — Project Status

> Single source of truth for phase progress. Updated at the end of every phase.

| Phase | Name | Status | Report |
|---|---|---|---|
| 0 | Discovery | ✅ COMPLETE | `DISCOVERY.md` |
| 1 | Architecture | ✅ COMPLETE | `ARCHITECTURE.md`, `DATABASE_SCHEMA.md`, `API_CONTRACT.md`, `BUSINESS_RULES.md` |
| 2 | UI/UX Design System | ✅ COMPLETE | `DESIGN_SYSTEM.md`, `docs/screenshots/` |
| 3 | Backend Foundation | ✅ COMPLETE | `backend/app`, `backend/tests` |
| 4 | Core POS | ✅ Complete — redesign, Russian UI, refunds, payment history, printing | `docs/STAGE4_7_VERIFICATION.md` |
| 5 | Inventory & Recipes | ✅ Complete (levels, movements, purchases, adjustments, sale returns) | `docs/STAGE4_7_VERIFICATION.md` |
| 6 | Finance (Expenses, Cash, Reports) | ✅ Complete (expenses, reports, refunds in shift reconciliation) | `docs/STAGE4_7_VERIFICATION.md` |
| 7 | Telegram Reporting | 🚧 Partial (settings + outbox; no worker) | — |
| 8 | QA & E2E Scenarios | ✅ 139 backend, 44 unit, 8/8 Playwright E2E, Ruff/tsc clean; no Windows CI | `FINAL_RELEASE_REPORT.md` |
| 10 | Multi-cafe isolation | ✅ `cafe_id` on all business tables, session-bound tenancy, per-cafe tables/settings/counters, admin per-cafe metrics, migration `f1a2b3c4d5e6` applied | `FINAL_RELEASE_REPORT.md` §11 |
| 9 | Windows Packaging | 🟡 Implemented — Tauri 2 shell, PyInstaller sidecar, NSIS and CI config; macOS-verified; Windows build/install pending | `docs/WINDOWS_BUILD.md` |

## Master-prompt stages (2026-12-02)

| Stage | Status |
|---|---|
| 1 — UI/UX redesign + Russian localization | ✅ 7-item Russian nav, centralized `t()`, redesigned screens |
| 2 — Product images | ✅ upload/replace/remove, magic-byte + 5 MB validation, local storage, fallback |
| 3 — Cash shift lifecycle | ✅ open/close, counted/expected/difference, required comment on mismatch |
| 4 — Refunds & payment history | ✅ reversible, idempotent, capped, cash-ledger aware, restock, history screen |
| 5 — ESC/POS printing | ✅ 58/80 mm, CP866, durable spool, auto-print, reprint, test slip |
| 6 — Backups | ✅ scheduled thread, integrity/checksum, age-based retention, images included in data dir |
| 7 — RBAC | ✅ admin/cafe_owner only; invalid roles have no surface; deactivation revokes sessions |
| 8 — Windows desktop | 🟡 Tauri shell + sidecar + NSIS implemented; Windows build/install pending |
| 9 — Regression & release | 🚧 Suites green locally; Windows installer verification outstanding |

## Multi-cafe update (2026-12-03)

**Complete and verified.** Every business table is tenant-scoped; historical
rows (5 categories, 11 products, 10 tables, 5 orders, 3 payments, 3 shifts,
6 stock movements) were assigned to the operator-approved **demo** cafe (#4).
Table management (create/edit/deactivate, capacity, search, per-cafe unique
numbers), KGS formatting (`1 500 сом` / `1 500 so'm`) and the admin per-cafe
metrics panel are live. Verified: 139 backend tests, 44 frontend unit tests,
8/8 Playwright E2E, Ruff and tsc clean,
live migration `integrity_check=ok` and no FK violations.

## Virtual keyboard update (2026-12-03)

**Complete and verified.** Mouse/touch-only operation now works across the app:
a single global keyboard manager opens full RU/EN QWERTY (Shift, Caps Lock,
punctuation, Clear, Backspace, Enter, Hide, live RU/EN switch) for text fields
and a compact numeric keypad for integer, decimal, phone and masked PIN fields.
Eligible inputs are detected from `data-vk`/`type`/`inputmode`, so menu, table,
admin, settings, expense, cash and checkout forms are covered without changing
their state or validation. The panel is bottom-docked, the page/modal reserves
its height and scrolls the field into view, and pointer presses are buffered
until the click lands so the panel can never swallow it. The login PIN keeps its
built-in keypad. Verified: 44 Vitest tests (24 new), 8/8 Playwright E2E (3 new),
`tsc` clean, production build ok, 139 backend tests unchanged.

## Current Gate

**Stage 2.1 financial fixes are complete and verified.** V-10 (concurrent
distinct-UUID overpayment), V-11 (discount-PIN policy), V-12 (duplicate replay audit),
V-06 (receipt counter on replay) and V-14 (late request commit) are fixed with
real-server and deterministic regression tests (`docs/STAGE2_VERIFICATION.md` §8).
Stage 3 (POS redesign) is unblocked and follows `docs/STAGE3_PLAN.md`. Still needing a
product decision: the cashier role (V-04), receipt-gap policy for failed
prints/refunds (V-06 policy), and the other items in `docs/OPEN_QUESTIONS.md`; V-13
(decorative F2/F9/+ hints) is scheduled for the Stage 3 keyboard work.

## Stage 0 — Master-Prompt Audit & Plan (2026-12-02)

Full audit against the product-redesign / Windows-release master prompt, with a staged
plan for Stages 1–9: `docs/STAGE0_AUDIT_AND_PLAN.md`. No code, schema or data changed.

**Baseline re-verified**
| Check | Result |
|---|---|
| `PYTHONPATH=. .venv/bin/python -m pytest -q` | **101 passed** |
| `npx tsc --noEmit` | **0 errors** |
| `npm test` (Vitest) | **16 passed** (4 files) |
| Alembic head | `c3d8e5f1a920` |
| Live DB | users 4 · cafes 3 · products 11 · orders 2 · payments 2 · shifts 3 · audit 74 |

**Findings**
- Implemented and preserved: financial core (orders, atomic payments, shifts/ledger,
  audit, RBAC, settings, backups, inventory, reports).
- Missing: Russian i18n, product images (upload/serve/UI), refunds, payment history,
  ESC/POS printing, Tauri shell/installer/Windows CI.
- Divergent: UI is Uzbek; 9-item nav with duplicates and debug `Manba: GET …` copy;
  text-only product list; no daily/weekly/monthly reports.
- Open defects carried forward: V-07 (−0), V-08 (clipped placeholder), V-09 (no focus
  trap), V-13 (dead shortcuts).
- New risks: N-01 Windows build host, N-02 printer hardware, N-03 i18n rollout,
  N-04 offline image storage, N-05 refund COGS, N-06 print isolation, N-07 restore.

**Decisions recorded (product directive):** D-035 single-cafe (no `cafe_id`), D-036 two
roles only (no cashier), D-037 Russian default, D-038 local image storage, D-039 printing
is read-only w.r.t. payment state.

**Next:** Stage 1 (UI/UX redesign + Russian localization). Stages 5 and 8 need on-site
printer details and a Windows build host respectively; Stages 1–4 are unblocked.

## Stage 2 — Security & Financial Integrity (2026-12-02)

Audit: `docs/PROJECT_AUDIT.md`. Independent verification:
`docs/STAGE2_VERIFICATION.md`. Unresolved decisions: `docs/OPEN_QUESTIONS.md`.

**Implemented**
- C-01: POS/finance/settings/backup routes require a `cafe_owner` session; admin is
  rejected; launch token alone → 401. `bootstrap` and `audit` are owner-only.
- H-01: real authenticated actor in `audit_log.actor` and in ledger `created_by`
  (orders, payments, cash shifts/adjustments, stock purchases/adjustments, expenses).
- C-02: payment UUID idempotency with the unique `payments.uuid` index; replay of
  the **same** UUID returns the original payment/receipt; mismatched reuse → 409.
  Stage 2.1 adds an atomic conditional balance reservation, so concurrent **distinct**
  UUIDs can no longer overpay the order (V-10 fixed).
- C-03: `received_minor`, server-computed `change_minor`, under-tender rejected,
  non-cash change rejected (422).
- C-06: discount PIN verified against `settings.pos.pin_hash` (403 codes).
- H-08: login throttle + temporary lockout (429 `TOO_MANY_ATTEMPTS`).
- H-11: settings allow-list; unknown keys and `pin_hash` rejected (422).
- H-03: centralized 401 handling clears the session and returns to `/login`.
- H-09: app error boundary, real health polling, offline banner, explicit
  loading/checking/offline states.
- H-05: toast manager — max 3 visible + queue, dedupe, 3 s/6 s/persistent severity,
  pause on hover/focus, manual close, ARIA roles, per-card timer cleanup.
- H-02 (partial): fake printing success toasts removed; print buttons are disabled
  until the printer endpoint exists (Phase 9).
- H-06: live Asia/Bishkek clock/date and real server/Telegram configuration status.

**Verified**
| Check | Result |
|---|---|
| `PYTHONPATH=. .venv/bin/pytest` | **101 passed**, 1 warning (includes real-server concurrency suite) |
| `ruff check app tests alembic` | All checks passed |
| `alembic upgrade head` + `alembic check` | head `c3d8e5f1a920`; no new upgrade operations |
| `npx tsc --noEmit` | 0 errors |
| `npm test` (Vitest + RTL) | 4 files, **16 passed** |
| `npm run e2e` (real backend) | **5 passed** |
| `npm run build` | 415.33 kB / **118.80 kB gzip**, CSS 18.58 kB |
| UI inspection | 4 viewports × 16 screens, **73 screenshots**, 0 overflow, 0 console errors |

**Independent verification (2026-12-02)**
- All 11 Stage 2 claims checked against code and a real server; evidence in
  `docs/STAGE2_VERIFICATION.md` §1.
- Fixed while verifying: parallel payment replay 500s (atomic counter + payment
  upsert, D-030), `GET /orders?status=active` 500 with payments, and disabled-account
  enumeration (D-031).
- Found and still open: no `cashier` role (V-04), permissive `uuid` format (V-05),
  `−0` report display (V-07), clipped search placeholder at 1280 (V-08), dialogs do
  not trap focus (V-09), decorative F2/F9/+ hints (V-13).
- **Defects from the independent re-run, all fixed in Stage 2.1:** **V-10 (Critical)**
  concurrent distinct-UUID payments overpaid the order; **V-11 (Medium)** settings
  accepted a discount PIN that `DiscountIn` could never authorize; **V-12 (Medium)** an
  idempotent replay wrote a duplicate `payment.received` audit row; **V-06** a losing
  replay consumed a receipt number.
- Frontend tests now exist: 16 Vitest tests and 5 Playwright flows against a temporary
  real FastAPI sidecar. `docs/OPEN_QUESTIONS.md` records the new cashier-role,
  receipt-gap, V-10/V-11/V-12 dependencies.
- Re-ran the evidence set at verification time (80 pytest); after the Stage 2.1
  regression suites the full backend suite is **101 passed**, with ruff, tsc, 16 Vitest,
  5 Playwright and 73 screenshots still green.

**Stage 2.1 — financial-integrity fixes (2026-12-02)**
- **V-10 (Critical) fixed:** `order_service.pay()` reserves the balance with one
  atomic conditional `UPDATE … WHERE status IN (active) AND outstanding_minor >= amount`,
  then re-reads the order and ledger inside the request transaction. Losers get 409
  `OUTSTANDING_EXCEEDED`; same-UUID replays still return the stored result. No Python
  mutex. Works on SQLite (single writer + predicate re-evaluation) and PostgreSQL
  READ COMMITTED (row lock + re-check).
- **V-11 fixed:** one `validate_discount_pin` policy (4–12 characters) shared by
  settings writes and `DiscountIn`; empty clears, whitespace-only is rejected, legacy
  PINs without `pin_length` are flagged `pin_needs_reset` but still verify.
- **V-12 fixed:** `pay()` returns `created`; the router writes `payment.received` only
  when a new payment row was inserted. Replays return the original result and add no
  audit row.
- **V-06 fixed:** the receipt counter is allocated after the balance reservation and
  the same-UUID re-check, inside the transaction; an 8-way same-UUID burst advances it
  by exactly 1 and a failed payment consumes no number.
- **V-14 (found while stress-testing) fixed:** the request transaction was committed in
  dependency teardown, after the response was sent, so a follow-up request could miss a
  just-created row (intermittent 404). A response-boundary middleware now commits
  successful requests before headers are sent; errors still roll back. Deterministic
  ASGI tests read from a separate connection at `http.response.start`.
- New tests: `backend/tests/api/test_stage21_pin_and_audit.py` (10) and
  `backend/tests/integration/test_payment_concurrency.py` (9, real uvicorn + direct
  SQLite assertions). The forced-contention test fails (`[201, 201]`, paid 20 000) on
  the old check-then-insert logic and passes (`[201, 409]`, paid 10 000) on the fix.
- Evidence: 20/20 two-UUID races → one 201 + one 409, 0 overpaid, contiguous receipts,
  0 audit mismatches; 8-way same-UUID burst → one receipt, one payment, counter +1,
  one audit row. Full details in `docs/STAGE2_VERIFICATION.md` §8.

**Not done in this stage**
- Multi-cafe data isolation (C-04) — schema decision pending (`OPEN_QUESTIONS` §1).
- Cashier role and its permission model (`OPEN_QUESTIONS` §7).
- Refunds, completed payment history, receipt/print endpoints (Phase 4 remaining).
- Printing and Telegram worker (Phase 9 / Phase 7).
- Visual regression baseline, Windows CI and Tauri shell (Phase 8/9); the current
  Playwright run uses the installed Chrome channel on macOS.

## Phase 3 Summary — Backend Foundation (2026-12-01)

Delivered the runnable FastAPI sidecar foundation on top of the Phase 1 schema.

**Implemented**
- SQLite engine (WAL, `synchronous=NORMAL`, FK ON, `busy_timeout` 5 s), Alembic
  initial migration with seed data (10 tables, 5 categories, 3 payment methods,
  settings defaults, 5 expense categories), pre-migration backup, programmatic
  `upgrade head` on startup.
- 25-table ORM model set across 10 modules, with the active-order and one-open-shift
  partial unique indexes.
- Core: money/quantity math (Decimal, HALF_UP), business time (Asia/Bishkek),
  launch-token comparison, PBKDF2 PIN hashing, unified `{detail, code, field_errors}`
  errors, transactional receipt counters.
- Services: catalog + recipes, tables (derived status/history), cash shifts and
  register reconciliation, settings (secret redaction), audit trail, backups
  (create/list/verify/restore + retention), daily totals.
- API (`/api/v1`, token required on every route, 23 paths): health, shutdown,
  bootstrap, about, audit; tables CRUD/history; categories/products/recipes;
  cash-shifts + cash-register; settings sections; backups + restore.
  OpenAPI schema generated at `/openapi.json`.
- Tests: 38 passing (`unit/test_money.py`, 6 API modules, migration integration).
  Covers auth/401, validation error shape, seed state, catalog/recipe validation,
  shift lifecycle and reconciliation, settings PIN redaction, backup restore,
  migrations idempotency, WAL/FK pragmas.

**Fixed while verifying**
- WAC formula was off by ×1000 (`core/money.py` + BUSINESS_RULES §7 amended).
- Invalid ORM relationship targets (`Mapped[object]`) blocked mapper configuration.
- Restore now moves stale `-wal`/`-shm` aside and verifies with
  `PRAGMA integrity_check` instead of byte equality (SQLite backup copies are not
  byte-identical).
- `ConflictError(status=...)` call removed; ruff config scoped for FastAPI `Depends`
  and SQLAlchemy forward references.

**Deferred by phase plan (not Phase 3 scope)**
- Orders/payments/refunds, inventory, expenses, reports, Telegram: Phases 4–7.
- Product image upload and printer test endpoint: not used by the UI yet; printer
  work belongs to Phase 9.

**Acceptance criteria**
| Criterion | Result |
|---|---|
| `alembic upgrade head` creates and seeds schema, repeat is a no-op | ✅ integration test |
| Every endpoint rejects a missing/wrong token with 401 `UNAUTHORIZED` | ✅ API test |
| Seed data served by `/bootstrap` (tables/categories/methods/settings) | ✅ API test |
| Business invariants enforced server-side with `code` + `field_errors` | ✅ validation tests |
| Cash shift open/close reconciliation matches the ledger | ✅ API test |
| Backups create manifests and restore a consistent snapshot | ✅ API test |
| Secrets (PIN hash, raw PIN) never returned or audited | ✅ settings tests |
| Full backend suite green + ruff clean | ✅ 38 passed, `ruff check app tests` |

## Phase 0 Summary (2026-12-01)

- Repository was empty; git initialized (`main`).
- Dev environment: macOS 27 (Apple Silicon), Python 3.11.9, Node 24, Rust 1.99, Docker Desktop.
- Key constraint identified: **Windows packaging must run on Windows CI** (no cross-compilation).
- Printer connection type recorded as an open question for the cafe owner.
- No code written.

## Key Risks (tracked)

- R1: Windows packaging path (High) → early CI verification planned.
- R2: Printer model unknown (Medium) → queue-based RAW printing abstraction.

See `DISCOVERY.md` §10 for the full register.
