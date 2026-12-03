# CafePOS — Changelog

## [Unreleased] — 2026-12-03 — Tauri 2 Windows shell and installer configuration
- **New:** `desktop/src-tauri/` Tauri 2 shell with a 1366×768 native window,
  app icon set, single-instance focus, random per-launch API token, dynamic
  loopback port, handshake/`health` wait, and graceful sidecar shutdown.
- **Data:** `%APPDATA%\CafePOS` (`cafepos.db`, `backups`, `images`, `logs`,
  `print_queue`), passed to the sidecar via `CAFEPOS_DATA_DIR`; installers and
  uninstallers never touch it.
- **Sidecar:** `backend/cafepos-backend.spec` (PyInstaller onedir) bundles
  Alembic, Uvicorn imports and (on Windows) `win32print`/`win32api`/`win32con`;
  migrations resolve their files from the frozen bundle.
- **Frontend:** `backend_info` resolves the sidecar URL/token in the packaged
  app; browser dev/tests keep the `/api` proxy + dev token.
- **Installer:** NSIS per-machine configuration, desktop/Start Menu shortcuts,
  embedded offline WebView2, output `CafePOS-Setup.exe` via
  `scripts/build-windows.ps1` and `.github/workflows/windows-package.yml`.
- **Verified here (macOS):** cargo check, Tauri dev and **release** shell
  launches with auto-spawned sidecar (release resolves it from the staged
  resource layout), AppData layout, migrations, packaged sidecar
  handshake/health/DB integrity, graceful exit 0, restart persistence,
  `npx tauri build --no-bundle`, `tsc`/build. **The Windows `.exe` was not
  built or installed here.** See `docs/WINDOWS_BUILD.md`.

## [Unreleased] — 2026-12-03 — Windows printer integration
- **New:** `GET /print/printers` discovers installed Windows spooler queues
  (`win32print.EnumPrinters`, default printer, status in Russian) and falls back
  to CUPS `lpstat` for macOS/Linux development.
- **Settings → Принтер:** printer is now selected from the installed list, with
  «Обновить список», current selection, copies 1–5, 58/80 mm, auto-print, and a
  test print that saves the form first.
- **Failures:** Windows spooler errors are translated into actionable Russian
  messages (offline, no paper, missing driver, spooler down, access denied);
  failed/pending jobs are shown with their reason and a retry button. Checkout
  and receipt page no longer toast “success” for a failed print.
- **Receipt:** added order number and `сом` on the total; long product names
  are wrapped instead of truncated; the test slip prints a Cyrillic pangram.
- **Docs:** `docs/WINDOWS_PRINTER.md` (audit, test matrix, limitations),
  API_CONTRACT §2.12.
- **Verified here:** 139 backend tests, Ruff, `tsc`, production build. Windows
  detection, physical 58/80 mm printing and Cyrillic on hardware were **not**
  tested (no Windows host/printer); no `.exe` exists yet.

## [Unreleased] — 2026-12-03 — Reports: real COGS and stock flow
- **Fixed:** products sold with stock mode «Без учёта» snapshotted
  `unit_cost_minor = 0`, so COGS was always 0 and the profit report showed the
  full revenue as profit. The close now snapshots `product.cost_price_minor`
  (`cost_source = 'product'`); for the existing paid order the snapshot was
  repaired from the product cost that was in effect at sale time. Live data now
  reports 1 860 сом sales, 480 сом COGS, 1 380 сом net profit.
- **New:** `GET /reports/inventory?from=&to=` and a «Склад» / «Ombor» tab in
  Reports — per product received, issued, current balance and stock value for
  the period (kg and piece units both use the stored unit).
- **Docs:** BUSINESS_RULES §7 `cost_source` table and API_CONTRACT §2.9 updated.
- **Verified:** 136 backend tests, Ruff clean, `tsc` clean, production build ok,
  Reports page and the new tab render the live figures in Chrome.

## [Unreleased] — 2026-12-03 — Checkout: restore missing payment methods
- **Fixed:** cafes that were not the tenant-backfill target (1–3, including
  «Choyxona») had no payment methods after migration `f1a2b3c4d5e6`, so checkout
  showed «Способы оплаты не настроены» / «To'lov usullari sozlanmagan» and the
  confirm button stayed disabled (the API rejects a payment without a method).
  New migration `h8d1e2f3a4b5` seeds the standard Naqd / Karta / Pul o'tkazmasi
  trio for every cafe that has none; cafes with their own methods are untouched.
  Automatic pre-change backup: `data/backups/cafepos-pre-payment-methods-*.db`.
- **Verified on live data:** cafe 1 returns three methods from the API, table 12
  order №6 remains `awaiting_payment`, `integrity_check=ok`, no FK violations;
  in Chrome the checkout page lists the cash method and the confirm button is
  enabled. Ruff and `alembic check` are clean (head `h8d1e2f3a4b5`).
- **Known related gap:** the same migration re-pointed expense categories to the
  demo cafe, so cafes 1–3 still have none; not touched here.

## [Unreleased] — 2026-12-03 — Smart on-screen keyboard (mouse/touch only)
- **New:** a single global virtual keyboard system
  (`desktop/src/components/keyboard/`) for touchscreen POS use. It opens on
  focus of any eligible field: full RU ЙЦУКЕН and EN QWERTY layouts with
  Shift, Caps Lock, punctuation, Clear, Backspace, Enter, Hide and a live
  RU/EN switch; a compact numeric keypad for integer, decimal, phone and PIN
  modes (masked PIN fields stay masked); no keyboard for dates, files,
  checkboxes, dropdowns, read-only or disabled fields.
- **Integration:** wired once in `App.tsx`, so menu, categories, tables,
  admin cafe/owner forms, settings, expenses, cash, checkout amounts, search
  and notes all work without a physical keyboard. Edits respect the cursor
  and selection, existing controlled inputs and validators, and never touch
  the API or database. The login PIN keeps its dedicated keypad.
- **Behaviour:** the panel is bottom-docked and centered over the workspace,
  the page/modal reserves its height and scrolls the focused field above it,
  Escape hides it without closing a modal, Enter moves to the next field, and
  the chosen RU/EN layout is remembered for the session. Physical keyboards
  continue to work unchanged.
- **Verified:** 44 Vitest tests (24 new keyboard regressions), 8/8 Playwright
  E2E (3 new: dish entry, table dialog, admin owner form), `tsc` clean,
  production build ok, 135 backend tests unaffected.

## [Unreleased] — 2026-12-03 — Multi-cafe isolation, table management, KGS
- **Tenancy:** `cafe_id` (NOT NULL, FK, indexed) on products, categories,
  recipes, tables, orders, order items, payments, refunds, refund items, shifts,
  cash movements, expenses, expense categories, stock levels/movements,
  suppliers, purchases, payment methods and telegram outbox. Settings and
  receipt counters are keyed by cafe. Migration `f1a2b3c4d5e6` rebuilt affected
  tables, backfilled history to the approved **demo** cafe (#4), then verified
  `integrity_check=ok` and zero FK violations. Automatic pre-migration backup
  retained.
- **Enforcement:** `require_cafe_owner` binds the session cafe; services filter
  every read/write through `app/core/tenant.py`; cross-cafe ids return 404.
  Owners cannot access full-database backups (admin-only).
- **Tables:** full CRUD/deactivation, number/name/capacity, search and status
  filters, per-cafe unique numbers, active-order deletion guard, closed-order
  history endpoint. Two cafes may each own table №1.
- **Menu & currency:** visual photo cards retained; all money is formatted by
  one KGS formatter as `1 500 сом` / `1 500 so'm` (`ru-KG`, integer minor units).
  New cafes receive their own settings, payment methods and expense categories.
- **Admin:** per-cafe dashboard showing orders, revenue, refunds, products and
  tables per cafe; global totals remain separate.
- **Verified:** 135 backend tests (5 new isolation tests covering all tables,
  cross-cafe ids, duplicate numbers, occupied-table deletion, empty new cafe,
  photo upload), 20 Vitest tests (KGS/quantity formatting), 5/5 Playwright E2E,
  Ruff clean, `tsc` clean, production build ok. Physical ESC/POS printing and
  Windows packaging remain unverified.

## [Unreleased] — 2026-12-02 — Bilingual UI (Uz/Ru) + Russian backend errors
- **Language switch:** the interface ships complete Russian and Uzbek (Latin)
  dictionaries (608 keys each) and a **Настройки → Язык** section; the choice is
  stored in the `language` setting and applied immediately, with the local copy
  cached for the login screen. Labels that were fixed at module level (nav, tabs,
  status/movement maps, dates) now follow the active language.
- **Fixed:** typing in the admin dialogs stopped after one character — the modal's
  focus-trap effect depended on a freshly created `onClose` and re-focused on each
  keystroke; it now runs once and prefers the first form field.
- **Backend messages:** all validation/error `detail` strings are Russian, so toasts
  no longer mix Uzbek text into the interface; default language/footer of new
  installations are Russian.
- **Verified:** `tsc` clean, 16 frontend unit tests, 5/5 Playwright E2E, 129 backend
  tests, Ruff clean, production build ok; language switch exercised in Chrome in
  both directions and the setting restored to Russian.

## [Unreleased] — 2026-12-02 — Final audit & release gate
- Full audit recorded in `FINAL_RELEASE_REPORT.md`: core is operational; Windows
  desktop packaging is **not implemented** (no Tauri/Electron shell), so no `.exe`
  was produced. Reproducible build procedure: `docs/WINDOWS_BUILD.md`.
- **Fixed:** dashboard 500 (`unique()` on a joined collection load), `refunds`
  foreign-key drift (new migration `e7a1b2c3d4e5`), refund concurrency race (order
  lock before the cap check), stray-role login 500, Uzbek API fallbacks in the
  Russian UI, modal focus trap, `−0` display, and stale Uzbek E2E selectors.
- **Verified:** 129 backend tests, Ruff clean, `alembic check` clean, DB
  `integrity_check=ok` with zero FK violations, 16 frontend unit tests, 5/5
  Playwright E2E against a real temp backend, `tsc` clean and production build ok.
- Known release gaps: physical printer test, images not included in backup files,
  and the missing desktop shell (the Uzbek backend error text was localized later).

## [Unreleased] — 2026-12-02 — Stages 1–7: redesign, images, refunds, printing, backups, RBAC
- **UI:** Russian-only interface via a centralized `t()` dictionary; 7-item navigation
  (Касса, Заказы, Меню, Склад, Финансы, Отчёты, Настройки); redesigned login, tables,
  table order, product selection, checkout, receipt, products (photo grid), inventory,
  stock-in, expenses, cash shift, reports, settings, admin dashboard.
- **Product images:** multipart upload/replace/remove with magic-byte validation
  (JPG/PNG/WEBP), 5 MB cap, local storage under `<data_dir>/images/products`, static
  read-only serving with `nosniff`, fallback placeholder. Fixes a missing `unique()` in
  the dashboard query that returned HTTP 500 when an active order had items.
- **Cash shifts:** close flow shows counted/expected/difference and requires a comment
  on mismatch; closed shifts remain immutable.
- **Refunds & payment history:** new `refunds` columns + `payments.created_by` migration
  `d4e9f6a2b031`; idempotent refunds capped at captured−refunded, cash-ledger reversal,
  optional restock (`sale_return`), refund slips, `/payments` history with filters and a
  new «История платежей» screen with refund dialog.
- **Printing:** CP866 ESC/POS renderer for 58/80 mm, durable spool under
  `<data_dir>/print_queue`, RAW Windows send via optional `pywin32`, auto-print after a
  new payment, test slip, job list/retry, print buttons in checkout and receipt preview.
- **Backups:** scheduled backup thread (interval from settings), age-based retention that
  never deletes pre-migration/pre-restore safety copies.
- **RBAC:** only `admin`/`cafe_owner` authenticate; any stray role is rejected with
  `INVALID_PIN` and has no surface; deactivating a user revokes existing sessions.
- **Docs:** API_CONTRACT, DATABASE_SCHEMA, DECISIONS (D-040…D-042), TASKS, PROJECT_STATUS
  and `docs/STAGE4_7_VERIFICATION.md` updated. Tests: **128 backend**, **16 frontend**,
  `tsc` and production build green.
- **Still open:** Stage 8 Tauri shell/Windows installer (needs a Windows host), physical
  ESC/POS printer verification, and Wave-1 UI polish items V-07/V-08. V-09 (modal focus
  trap) is fixed: dialogs are `role=dialog`/`aria-modal`, trap Tab, close on Escape and
  restore focus to the opener.

## [Unreleased] — 2026-12-02 — Stage 0 master-prompt audit & plan
- Audited the whole repository against the redesign / business-modules / Windows-release
  brief and wrote `docs/STAGE0_AUDIT_AND_PLAN.md` (Stages 1–9 with tests and acceptance).
- Re-verified the baseline: **101 backend tests**, **16 Vitest**, `tsc` clean, Alembic
  head `c3d8e5f1a920`. Inspected the live SQLite DB (4 users, 3 cafes, 11 products,
  2 orders, 2 payments, 3 shifts, 74 audit rows) — no data touched.
- Classified gaps: missing Russian i18n, product images, refunds, payment history,
  thermal printing, and the Tauri/installer pipeline; divergent nav/language/debug copy.
- Recorded resolved product decisions D-035…D-039 (single-cafe schema, two roles only,
  Russian default, local image storage, print isolation from payment state).
- Updated `TASKS.md`, `PROJECT_STATUS.md`, `DECISIONS.md`. No code or schema changes.

## [Unreleased] — 2026-12-02 — Stage 2.1 financial-integrity fixes
- **V-10 (Critical) fixed.** `order_service.pay()` now reserves the order balance with
  one atomic conditional `UPDATE … WHERE status IN (active) AND outstanding_minor >=
  amount`, re-reads the order and the payment ledger inside the request transaction,
  and keeps the unique-UUID insert. Two concurrent payments with different UUIDs can
  no longer both succeed: 20/20 forced races returned one 201 + one 409, 0 orders
  overpaid, one payment/cash movement/receipt/audit row each. No Python mutex; valid
  on SQLite and PostgreSQL READ COMMITTED.
- **V-11 fixed.** A single `validate_discount_pin` policy (4–12 characters) is used by
  both settings writes and `DiscountIn`; whitespace is trimmed, empty clears,
  whitespace-only is rejected, and legacy PINs without `pin_length` are flagged
  `pin_needs_reset` while the old hash still verifies.
- **V-12 fixed.** `pay()` returns a `created` flag and the router writes
  `payment.received` only for a new payment row; replays return the original result and
  add no audit row. The audit payload now includes `payment_uuid`.
- **V-06 fixed.** The receipt counter is allocated after the balance reservation and
  same-UUID re-check, inside the transaction. An 8-way same-UUID burst advanced the
  counter by exactly 1; failed payments consume no number.
- Added `backend/tests/api/test_stage21_pin_and_audit.py` (10 tests) and
  `backend/tests/integration/test_payment_concurrency.py` (9 tests against a real
  `uvicorn` process and direct SQLite assertions). The forced-contention test fails on
  the old logic (`[201, 201]`, paid 20 000) and passes on the fix (`[201, 409]`, paid
  10 000).
- **V-14 (High) fixed while stress-testing the new suite.** The request transaction
  was committed in dependency teardown, after the response was sent, so a client could
  receive 201 and immediately issue a follow-up request that missed the new row
  (intermittent `404 Buyurtma topilmadi` when creating an order and adding its first
  item). `get_session` now registers the session on `request.state` and a
  response-boundary middleware commits successful responses before headers are sent;
  errors still roll back. Deterministic ASGI tests read from a separate connection at
  `http.response.start` and fail without the middleware.
- Re-verified the stack: **101 backend tests passed**, ruff clean, `alembic check`
  clean, tsc clean, 16 Vitest, 5 Playwright (real backend), production build green.
- Updated `docs/STAGE2_VERIFICATION.md` §8, `docs/PROJECT_AUDIT.md`,
  `docs/STAGE3_PLAN.md`, `docs/OPEN_QUESTIONS.md`, `TASKS.md`, `PROJECT_STATUS.md`,
  `DECISIONS.md` (D-033). Stage 3 is unblocked; V-13 remains open for the keyboard work.

## [Unreleased] — 2026-12-02 — Independent verification re-run
- Re-ran the full evidence set: **80 backend tests**, ruff clean, tsc clean,
  **16 Vitest**, **5 Playwright** against a real backend, and 73 screenshots at
  1280/1366/1440/1920 (0 overflow, 0 console errors).
- Found **V-10 (Critical):** two concurrent payments with **different** UUIDs both
  pass the `outstanding_minor` check and overpay the order / double-count the cash
  register (13/15 probe orders). The Stage 2 suite only covered same-UUID replay.
  Not fixed in this change; logged as a release blocker in `TASKS.md`.
- Found **V-11 (Medium):** settings accept a discount PIN outside the 4–12 character
  range that `DiscountIn` enforces, so a saved PIN can never authorize a discount.
- Found **V-12 (Medium):** an idempotent payment replay writes a duplicate
  `payment.received` audit row.
- Confirmed V-06 (concurrent duplicate retries can skip receipt numbers: 8 parallel
  same-UUID requests advanced the counter by 8), V-07 (`−0` in reports), V-08
  (clipped search placeholder at 1280) and V-09 (no modal focus trap).
- Found **V-13 (Medium):** the UI advertises F2/F9/+ shortcuts but none of them has a
  key handler; only login digits, Enter on a table card and Escape on a dialog work.
- Updated `docs/STAGE2_VERIFICATION.md`, `docs/STAGE3_PLAN.md` (V-10 precondition),
  `TASKS.md`, `PROJECT_STATUS.md`, `docs/OPEN_QUESTIONS.md`, `DECISIONS.md` (D-032).

## [0.4.1] — 2026-12-02 — Stage 2 verification, fixes and frontend tests
- Independent verification of all Stage 2 claims (`docs/STAGE2_VERIFICATION.md`).
- Fixed a parallel-replay race: receipt counter allocation is now one atomic SQLite
  upsert, and payment inserts use `ON CONFLICT (uuid) DO NOTHING`. Six concurrent
  requests with one UUID now return six 201s with one payment, receipt and movement
  (previously one 201 and five 500s). `D-030`.
- Fixed `GET /orders?status=active` (the POS page) returning 500 once an order had a
  payment by applying `.unique()` to the eager-loaded query.
- Disabled accounts now return the same 401 `INVALID_PIN` as unknown PINs, removing
  account enumeration. `D-031`.
- Added the frontend test stack: Vitest + jsdom + React Testing Library (16 tests:
  toasts, connection states, 401/payment contracts, error boundary) and Playwright E2E
  against a real temporary backend (login→sale→logout, payment replay, discount PIN,
  admin denial, expired session).
- Added four-viewport UI inspection (`1280/1366/1440/1920`), 73 screenshots and a
  machine-readable overflow/console/dialog/toast report; fixed the console 500s found.
- Added `docs/STAGE3_PLAN.md`; updated `TASKS.md`, `PROJECT_STATUS.md`,
  `OPEN_QUESTIONS.md` (cashier role and receipt-gap dependencies).
- Tests: **80 backend passed**, 16 Vitest passed, 5 Playwright passed, ruff/tsc clean.

## [0.4.0] — 2026-12-02 — Stage 2: Security & financial integrity
- Session-bound POS surface: orders, payments, tables, catalog, inventory, expenses,
  reports, cash, settings, telegram and backups now require a `cafe_owner` session
  (`D-025`). Admin accounts are rejected; the launch token alone returns 401.
- Real audit attribution: every mutation records the authenticated username as
  `actor`/`created_by` instead of the hardcoded `"cashier"`.
- Payment idempotency by client UUID (`D-026`), backed by the unique
  `payments.uuid` index; replay returns the original payment and receipt.
- Server-computed cash change: the API accepts `received_minor`, computes
  `change_minor`, rejects under-tender, and forbids change on non-cash methods.
- Discount PIN enforced server-side against `settings.pos.pin_hash` (`D-027`),
  with 403 `DISCOUNT_PIN_REQUIRED` / `INVALID_DISCOUNT_PIN`.
- Settings writes validated against a per-section allow-list; unknown keys and
  `pin_hash` are rejected with field errors (`D-029`).
- Login throttle: consecutive wrong PINs trigger a temporary 429 lockout (`D-028`).
- Frontend: centralized 401 handling (session cleared, redirect to `/login`),
  app-level error boundary, real `/health` connection banner/polling, real business
  clock and Telegram configuration status (no static date/status), rebuilt toast
  manager (max 3, queue, dedupe, severity timers, pause, ARIA, timer cleanup), and
  removed fake printing-success notifications (print stays disabled until Phase 9).
- Checkout reuses one payment UUID per attempt; discount dialog asks for the PIN
  only when one is configured.
- Tests: **78 passed** (was 64), including new regressions for RBAC, idempotency,
  change, discount PIN, settings allow-list and lockout; `ruff` clean; `tsc` and
  production build pass.
- Added `docs/PROJECT_AUDIT.md` (Stage 1) and `docs/OPEN_QUESTIONS.md`.

## [0.3.0] — 2026-12-01 — Phase 3: Backend Foundation
- SQLite engine with WAL/FK/busy_timeout pragmas, session-per-request transactions,
  Alembic initial migration + seed, pre-migration backup, startup upgrade.
- 25 ORM models across 10 modules, including ledger, outbox and audit tables.
- Core money/quantity math (Decimal, HALF_UP), Asia/Bishkek time, token auth,
  PBKDF2 PIN hashing, unified error model, transactional counters.
- Services: catalog/recipes, tables, cash shifts/register, settings (secret redaction),
  audit trail, backups/restore, daily totals.
- FastAPI app (`app.main:app`) with `/api/v1` (23 paths): system, tables, catalog,
  cash, settings, backups; OpenAPI at `/openapi.json`; standard `{detail, code,
  field_errors}` errors; 401 without the launch token.
- 38 pytest tests (unit/API/integration) — green; ruff clean.
- Fixed WAC rounding formula (×1000 error), invalid ORM relationship targets, and
  restore safety (WAL/SHM handling, logical verification). BUSINESS_RULES §7 amended.
- Decisions D-022 … D-024 logged.

## [0.2.0] — 2026-12-01 — Phase 2: UI/UX Design System
- Design system: tokens (colors/typography/spacing/elevation), component library
  (Btn, Badge, Card, Field, Stepper, Tabs, Modal, Empty, Money, Kbd, Toasts,
  Sidebar/Topbar, ReceiptPaper).
- All 14 spec screens + POS hub + products list implemented in Uzbek (Latin) at 1366×768.
- Working prototype flow: open table → add products → edit/void → discount →
  request bill → checkout (partial/full, change) → receipt → table freed.
- Automated layout audit (15 screens, zero overflow, zero console errors) and
  production build (109 KB gzip). Screenshot evidence in `docs/screenshots/`.
- Decisions D-018 … D-021 logged.

## [0.1.0] — 2026-12-01 — Phase 1: Architecture
- Created `ARCHITECTURE.md`: monorepo layout, Tauri↔sidecar lifecycle protocol,
  security model, offline guarantees, hardware compatibility review.
- Created `DATABASE_SCHEMA.md`: 25-table schema, Mermaid ER diagram, seed plan.
- Created `API_CONTRACT.md`: full REST surface, conventions, idempotency, error model.
- Created `BUSINESS_RULES.md`: state machines, money rules, financial formulas,
  inventory/cash/expense/telegram rules, backup & restore strategy, rule→test mapping.
- Decisions D-007 … D-017 logged.

## [0.0.0] — 2026-12-01 — Phase 0: Discovery
- Repository initialized (git, `main` branch).
- Environment audit: macOS dev machine, Windows 10 target, toolchain verified.
- Constraint identified: Windows packaging via CI (no cross-compilation).
- Printer connection recorded as open question.
- Created: `DISCOVERY.md`, `PROJECT_STATUS.md`, `DECISIONS.md`, `TASKS.md`,
  `CHANGELOG.md`, `OPEN_QUESTIONS.md`, `.gitignore`.
- No application code written (per Phase 0 rules).
