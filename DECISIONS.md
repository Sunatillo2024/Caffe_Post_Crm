# CafePOS — Decision Log

All significant architecture and product decisions. Each entry: ID, date, decision,
rationale, status (Proposed / Approved / Rejected / Superseded).

---

## D-001 — Greenfield, no legacy constraints
- **Date:** 2026-12-01
- **Decision:** Repository started empty; no compatibility requirements.
- **Rationale:** Discovery inspection found no code or data.
- **Status:** Approved

## D-002 — Git repository initialized with `main` branch
- **Date:** 2026-12-01
- **Decision:** Version control from Phase 0; all docs and code tracked.
- **Status:** Approved

## D-003 — Windows packaging will run on Windows CI (GitHub Actions), not on the macOS dev machine
- **Date:** 2026-12-01
- **Decision:** PyInstaller and Tauri/NSIS builds cannot be reliably cross-compiled from macOS.
  Development and testing stay on macOS; `windows-latest` CI builds the sidecar + installer in Phase 9.
- **Rationale:** Official tooling support; reproducible artifacts; zero additional hardware.
- **Status:** Approved (pending GitHub repo availability — see OPEN_QUESTIONS #4)

## D-004 — Printer integration defaults to Windows printer queue RAW pass-through
- **Date:** 2026-12-01
- **Decision:** Backend generates ESC/POS payloads and prints via `win32print` to a configurable
  named Windows printer queue, regardless of physical connection (USB/network/COM).
- **Rationale:** Uniform across connection types; works with vendor drivers; no low-level USB drivers.
- **Status:** Proposed (depends on actual printer model — OPEN_QUESTIONS #1)

## D-005 — Python sidecar packaged as PyInstaller onedir
- **Date:** 2026-12-01
- **Decision:** onedir (folder) mode rather than onefile for faster startup and lower RAM on the 2012 i5.
- **Status:** Proposed

## D-006 — Backend binds to 127.0.0.1 only; frontend talks over localhost HTTP
- **Date:** 2026-12-01
- **Decision:** Loopback-only API surface; no local network exposure of financial data.
- **Status:** Approved

## D-007 — Money as integer minor units (tyiyn) end-to-end
- **Date:** 2026-12-01
- **Decision:** DB and API carry integer tyiyn (1 KGS = 100 tyiyn); quantities as integer
  milli-units (×1000). `Decimal` used only inside `core/money.py` for intermediate math,
  HALF_UP rounding at each stored value.
- **Rationale:** SQLite stores SQLAlchemy `Numeric` as REAL by default (float hazard);
  integers are exact, fast, and unambiguous. Avoids rounding drift across layers.
- **Status:** Approved

## D-008 — Unified product model with stock_mode
- **Date:** 2026-12-01
- **Decision:** One `products` table for everything sellable; `stock_mode ∈ {none, simple,
  recipe}`. Recipe ingredients are themselves simple products. No separate menu/ingredient
  entity duplication.
- **Rationale:** Bottled water is both a menu item and a stock item; unification removes
  duplicate product rows and double bookkeeping.
- **Status:** Approved

## D-009 — Weighted average cost valuation
- **Date:** 2026-12-01
- **Decision:** Per-product WAC maintained transactionally in `stock_levels`; COGS comes
  from `stock_movements` (sale/consumption) with snapshot costs, not from order items.
- **Rationale:** Single source of truth for COGS; standard for cafes; FIFO adds complexity
  without business value here.
- **Status:** Approved

## D-010 — Stock consumption at order close
- **Date:** 2026-12-01
- **Decision:** Stock is deducted once, atomically, when the order is fully paid (close),
  not per item-add or per partial payment.
- **Rationale:** Dining orders change while open (voids, additions); consuming early would
  require reversal churn. Soft warning at add time, hard check at close.
- **Status:** Approved

## D-011 — Business date = cash shift date
- **Date:** 2026-12-01
- **Decision:** Every transaction inherits the business date of its open cash shift
  (fixed at shift open, Asia/Bishkek local). Refunds/corrections affect the day recorded.
- **Rationale:** Cash accounting standard; a shift crossing midnight stays on one date.
- **Status:** Approved

## D-012 — Order-level discount only (v1)
- **Date:** 2026-12-01
- **Decision:** Discounts are order-level (percent/fixed), PIN-protected, audited.
  Per-item discounts deferred (not requested; adds UI complexity).
- **Status:** Approved

## D-013 — Signed cash_movements ledger + reconciliation
- **Date:** 2026-12-01
- **Decision:** All register flows (payments, refunds, change, expenses, adjustments) are
  signed rows in `cash_movements`; close compares counted vs expected and stores difference.
- **Status:** Approved

## D-014 — Expense editability window
- **Date:** 2026-12-01
- **Decision:** Expenses editable while their business date's shift is open (or no shift);
  after close: reversal + new record, no deletion.
- **Status:** Approved

## D-015 — Docker Compose not used
- **Date:** 2026-12-01
- **Decision:** No Docker in dev/test; CI runners run backend/frontend natively.
- **Rationale:** Single-process SQLite app; containers add friction without isolation wins.
- **Status:** Approved

## D-016 — Receipt numbering per business date via counters table
- **Date:** 2026-12-01
- **Decision:** Sequential receipt numbers allocated transactionally from `counters`
  (`receipt:{date}`) on each payment/refund.
- **Status:** Approved

## D-017 — Launch-token API auth
- **Date:** 2026-12-01
- **Decision:** Tauri generates a random token per launch, passes it via env; every API
  call requires `X-CafePOS-Token`; constant-time compare.
- **Rationale:** Blocks other local processes from hitting the financial API.
- **Status:** Approved

## D-018 — Design system in plain CSS with design tokens
- **Date:** 2026-12-01
- **Decision:** No Tailwind/UI framework. Hand-rolled token CSS (`tokens.css` +
  `base.css`) + typed component library; system font stack (Segoe UI on Windows).
- **Rationale:** Full designer control, tiny bundle (3.7 KB CSS gzipped), zero extra
  deps, consistent look across every module by construction.
- **Status:** Approved

## D-019 — UI prototype as pure Vite app in Phase 2; Tauri shell deferred to Phase 9
- **Date:** 2026-12-01
- **Decision:** Phase 2 deliverable is the React frontend + design system + screenshot
  evidence, runnable via `npm run dev`. The Tauri Rust shell (src-tauri) is added in
  Phase 9 (Windows packaging) per the pipeline.
- **Rationale:** Screenshots and design review don't need a Rust compile; frontend code
  is identical either way.
- **Status:** Approved

## D-020 — Prototype fixtures strictly separated, deleted before shipping
- **Date:** 2026-12-01
- **Decision:** Phase 2 demo data lives only in `src/prototype/` (data.ts, store.tsx),
  clearly marked; every page will be rewired to the FastAPI API in Phases 3–4 and the
  prototype folder removed. No fixture ships in production.
- **Status:** Approved

## D-021 — HashRouter for desktop navigation
- **Date:** 2026-12-01
- **Decision:** `HashRouter` in the webview (no server-side routing needed for a local
  file:// bundle).
- **Status:** Approved

## D-022 — Thin routers, all rules in services; one transaction per request
- **Date:** 2026-12-01
- **Decision:** API routers only validate/translate; business logic stays in
  `app/services`. The request session is committed at the response boundary (before
  headers are sent, D-034) and rolled back for the entire request on any error, so
  mutating endpoints are atomic by construction (including their audit rows).
- **Rationale:** Matches ARCHITECTURE §3; avoids duplicated rules and partial writes.
- **Status:** Approved

## D-023 — Restore verifies logically, not by byte equality
- **Date:** 2026-12-01
- **Decision:** After copying a backup in, verify with `PRAGMA integrity_check` and the
  presence of `alembic_version`; move stale `-wal`/`-shm` files aside with the old DB.
  Manifest SHA-256 still protects the backup file itself before restore.
- **Rationale:** SQLite's backup API does not guarantee byte-identical files; stale WAL
  files from the replaced DB must never attach to the restored file.
- **Status:** Approved

## D-024 — WAC formula amendment (quantities cancel)
- **Date:** 2026-12-01
- **Decision:** `new_avg_cost_minor = HALF_UP(Σ(qty_milli × cost_minor) / Σ qty_milli)`;
  the earlier formula in BUSINESS_RULES §7 contained a spurious ×1000.
- **Rationale:** Both quantities are milli-units, so the ratio is unit-free and the
  result is already minor units per base unit. Verified by unit tests.
- **Status:** Approved (amends BUSINESS_RULES §7)

## D-025 — The cafe-owner surface requires a logged-in session
- **Date:** 2026-12-02
- **Decision:** Orders, payments, tables, catalog, inventory, expenses, reports,
  cash, settings, telegram and backup routes depend on `require_cafe_owner` in
  addition to the launch token. `/health`, `/about`, `/shutdown` and `/auth/*` stay
  transport-token-only. The launch token alone is never a cashier login, and admin
  accounts cannot use the POS surface.
- **Rationale:** Audit C-01 — the PIN/role model must be enforced server-side, not by
  hiding routes. It also makes audit attribution possible.
- **Status:** Approved

## D-026 — Payment idempotency and server-computed change
- **Date:** 2026-12-02
- **Decision:** `POST /orders/{id}/payments` requires a client-generated `uuid`
  (unique index on `payments.uuid`). A replay returns the stored payment and receipt.
  Cash payments accept `received_minor`; the server computes `change_minor` and
  rejects under-tender. Non-cash payments reject a `received_minor` different from the
  amount.
- **Rationale:** Audit C-02/C-03 — retries must not duplicate money, and change must
  not be trusted from the client.
- **Status:** Approved

## D-027 — Discount authorization is enforced by the backend
- **Date:** 2026-12-02
- **Decision:** When `settings.pos.discount_pin_enabled` is true and a PIN hash is
  configured, `POST /orders/{id}/discount` requires the PIN; missing/incorrect PINs
  return 403 `DISCOUNT_PIN_REQUIRED` / `INVALID_DISCOUNT_PIN`. The PIN is never stored
  or audited in plain text.
- **Rationale:** Audit C-06 — a UI-only prompt can be bypassed.
- **Status:** Approved

## D-028 — Login throttle with a temporary lockout
- **Date:** 2026-12-02
- **Decision:** Consecutive wrong PINs are counted in an internal `security`
  app-settings row (committed outside the login transaction so failures survive the
  rollback). At `login_max_attempts` (default 5) the login is locked for
  `login_lockout_seconds` (default 60) and returns 429 `TOO_MANY_ATTEMPTS`; a
  successful login resets the counter. The error never reveals whether a PIN exists.
- **Rationale:** Audit H-08 — a four-digit PIN must not be brute-forceable.
- **Status:** Approved

## D-029 — Settings writes use a per-section allow-list
- **Date:** 2026-12-02
- **Decision:** `PUT /settings/{section}` validates keys and types against an
  allow-list, rejects unknown keys (including `pin_hash`) with 422 field errors, and
  keeps raw PINs write-only (hashed before storage).
- **Rationale:** Audit H-11 — unrestricted merge allowed secret/privilege tampering.
- **Status:** Approved

## D-030 — Concurrency-safe payment replay and counter allocation
- **Date:** 2026-12-02
- **Decision:** Receipt counters are allocated with one atomic SQLite
  `INSERT … ON CONFLICT DO UPDATE … RETURNING` statement. Payment inserts use
  `ON CONFLICT (uuid) DO NOTHING` and then return the stored row (mismatched
  order/method/amount → 409). Active-order listing calls `.unique()` because the
  query eager-loads payment/refund collections.
- **Rationale:** Independent verification found 500s under parallel replay (V-01) and
  a broken POS list whenever an order had a payment (V-02). The unique index remains
  the final guard; SQLite write serialization makes the upserts atomic.
- **Trade-off:** A replay that loses the insert race still consumes a counter value,
  so receipt numbers can have gaps; this is tied to the open receipt-numbering policy.
- **Limitation found later (V-10):** the unique index only protects *the same UUID*.
  The `outstanding_minor` check is still a read-then-insert, so two **different**
  UUIDs submitted concurrently can both be accepted and overpay the order. Fixed in
  D-033 (Stage 2.1) with an atomic conditional balance reservation.
- **Status:** Approved for same-UUID replay; distinct-UUID overpayment fixed in D-033

## D-031 — Unknown and disabled accounts look identical at login
- **Date:** 2026-12-02
- **Decision:** A disabled account returns the same 401 `INVALID_PIN` as an unknown
  PIN and records the same failure counter. `ACCOUNT_INACTIVE` is no longer exposed.
- **Rationale:** Verification V-03 showed the 403 response revealed that a PIN
  belonged to an existing account.
- **Status:** Approved

## D-032 — Independent verification findings V-10…V-13 (open, not silently fixed)
- **Date:** 2026-12-02
- **Decision:** Record three new defects found by the independent re-verification and
  do **not** change their behaviour without a fix + regression test:
  - **V-10 (Critical):** concurrent payments with different UUIDs both pass the
    outstanding check and overpay the order / double-count cash.
  - **V-11 (Medium):** settings accept a discount PIN outside the 4–12 character
    range that `DiscountIn` requires, so the PIN can be saved but never used.
  - **V-12 (Medium):** an idempotent payment replay writes a duplicate
    `payment.received` audit row.
  - **V-13 (Medium):** the rendered F2/F9/+ keyboard hints have no handlers; either
    implement them with tests or remove the hints.
- **Rationale:** The Stage 2 test matrix only covered same-UUID replay. V-10 is a
  release blocker and a correctness fix, not a product decision. V-11/V-12 are local
  fixes. None were changed during verification to avoid mixing an unreviewed fix into
  the evidence.
- **Status:** Open — tracked in `TASKS.md` and `docs/STAGE2_VERIFICATION.md`

## D-033 — Stage 2.1: transactional payment reservation, PIN policy, audit-once
- **Date:** 2026-12-02
- **Decision:**
  1. **V-10:** `order_service.pay()` reserves the order balance with one atomic
     conditional `UPDATE orders SET outstanding_minor = outstanding_minor - :amount
     WHERE id = :id AND status IN (active) AND outstanding_minor >= :amount`.
     `rowcount == 0` means another request won; a same-UUID replay returns the stored
     payment, otherwise the request returns 409 `OUTSTANDING_EXCEEDED`. After the
     reservation the order and the payment ledger are re-read; a mismatch raises and
     the request transaction rolls back. No Python mutex is used.
  2. **V-06:** the receipt counter is allocated only after the reservation and the
     same-UUID re-check, inside the request transaction, so a losing replay or a
     failed payment never consumes a number.
  3. **V-12:** `pay()` returns `created`; the router records `payment.received` only
     when a payment row was inserted. Replays return the original result and add no
     audit row; the payload includes `payment_uuid`.
  4. **V-11:** `app/core/security.py` owns `DISCOUNT_PIN_MIN_LENGTH` (4),
     `DISCOUNT_PIN_MAX_LENGTH` (12) and `validate_discount_pin`; both
     `settings_service` and `DiscountIn` use it. Empty clears the PIN,
     whitespace-only is rejected, and `pin_length` is stored internally (never
     exposed) so legacy PINs are flagged `pin_needs_reset` while still verifying.
- **Rationale:** Independent verification V-10/V-11/V-12/V-06. The check-then-insert
  window was the root cause of the overpayment; the unique index only covered
  same-UUID replay.
- **Database guarantees:** SQLite WAL with `busy_timeout=5000` and one writer — the
  conditional UPDATE takes the write lock and the next writer re-evaluates the
  predicate after the wait. PostgreSQL READ COMMITTED — the UPDATE locks the order row
  and re-checks the `WHERE` clause after the wait. The counter uses the dialect-aware
  upsert + `RETURNING`. The counter and payment share the request transaction.
- **Trade-off / limitation:** PostgreSQL execution and SERIALIZABLE isolation were not
  run in this environment; they are documented for a CI job when a PostgreSQL
  deployment exists. Receipt gaps for failed prints/refunds remain `OPEN_QUESTIONS` #4.
- **Status:** Approved and verified (see `docs/STAGE2_VERIFICATION.md` §8)

## D-034 — Commit the request transaction before the response is sent
- **Date:** 2026-12-02
- **Decision:** `get_session` registers the request `Session` on
  `request.state.db_session`; `app/db/transactions.py` installs an HTTP middleware
  that commits that session for responses with status < 400 **before** the response
  headers are sent. Error responses are not committed; dependency teardown still rolls
  the transaction back. The teardown commit remains a safety net for direct calls.
- **Rationale:** FastAPI runs dependency teardown after the response. Committing there
  meant a client could receive `201` and immediately send a follow-up request on
  another pooled connection that could not yet see the row. The real-server
  concurrency suite exposed it as an intermittent `404 Buyurtma topilmadi` after
  creating an order (1 failure in 4 full-file runs).
- **Alternative rejected:** a sleep/retry in the client or test would hide the race
  and slow every write; committing in each route would duplicate transaction logic.
- **Guarantee:** every mutating endpoint using `get_session` (orders, payments, cash,
  inventory, settings, audit) becomes visible to new connections before its response
  leaves the process.
- **Regression:** `backend/tests/api/test_commit_boundary.py` drives the ASGI app and
  reads from a separate SQLite connection at `http.response.start`; removing the
  middleware makes it fail (`rows: 0 != 1`). Error responses leave no row.
- **Status:** Approved and verified

## D-035 — Single-cafe product; no multi-tenant schema
- **Date:** 2026-12-02
- **Decision:** CafePOS remains a single-computer, single-cafe installation. Domain
  tables (`tables`, `products`, `orders`, `payments`, `cash_shifts`, `expenses`, …) do
  **not** gain a `cafe_id`. Admin’s cafe/owner management is account administration for
  the platform, not data partitioning. Owner dashboards therefore stay global to the
  installation.
- **Rationale:** The master implementation prompt explicitly requires respecting the
  existing single-cafe decision and forbids unnecessary multi-tenant complexity. It also
  closes `docs/OPEN_QUESTIONS.md` #1 (audit C-04) without a schema migration.
- **Status:** Approved (product directive)

## D-036 — Two roles only: admin and cafe_owner
- **Date:** 2026-12-02
- **Decision:** No cashier account is introduced. `admin` handles system/cafe/owner
  administration, backups and security; `cafe_owner` operates the entire POS surface
  (cash, orders, menu, inventory, permitted refunds, reports, shifts, cafe settings).
  Permissions remain enforced server-side by `require_admin` / `require_cafe_owner`.
- **Rationale:** Closes `docs/OPEN_QUESTIONS.md` #7 / V-04 by product decision rather
  than by adding a role the product does not have.
- **Status:** Approved (product directive)

## D-037 — Russian is the default and only shipping UI language
- **Date:** 2026-12-02
- **Decision:** Replace hardcoded Uzbek interface copy with a centralized Russian
  dictionary and a `t()` helper. All navigation, forms, validation, errors, toasts,
  reports, empty states, confirmations and receipt text ship in Russian. Seed *content*
  (category/product names already stored in the DB) is data, not UI, and is not rewritten.
- **Rationale:** Master prompt §9. Centralization prevents per-component hardcoding and
  keeps future languages possible without a rewrite.
- **Status:** Approved (product directive)
- **Amended 2026-12-02 (D-043):** Russian stays the default, but the app now ships a
  complete Uzbek (Latin) dictionary too; the language is chosen in
  Настройки → Язык and stored in the `language` setting.

## D-038 — Product images stored locally beside the database
- **Date:** 2026-12-02
- **Decision:** Product photos are uploaded via multipart to the sidecar, validated by
  extension **and** magic bytes (JPG/JPEG/PNG/WEBP), size-capped, stored under
  `<data_dir>/images/products/`, and served read-only by FastAPI. `products.image_path`
  holds a relative path. No external image API and no internet dependency.
- **Rationale:** Master prompt §3 requires offline, reinstall-safe image storage and a
  fallback placeholder. Relative paths survive a data-dir move; the existing column needs
  no schema change.
- **Status:** Approved

## D-039 — Printing is a read-only side effect of the payment state
- **Date:** 2026-12-02
- **Decision:** Receipts are rendered to ESC/POS for 58 mm and 80 mm profiles and sent to
  a configurable Windows printer queue via RAW pass-through (`win32print`, guarded
  import). Printing is a separate endpoint from payment: a failed or skipped print never
  changes an order’s paid state, and payment never depends on a printer being present.
  Refund receipts share the receipt-number series.
- **Rationale:** Master prompt §6; `D-004` (queue RAW) and `OPEN_QUESTIONS` #2/#4. Keeps
  financial integrity independent of hardware.
- **Status:** Approved (hardware model still to be confirmed on site)

## D-040 — Refunds are additive reversals with an idempotency UUID
- **Date:** 2026-12-02
- **Decision:** A refund never edits or deletes a payment. It stores the reversed `payment_id`,
  the open `shift_id`/`business_date`, a reason, an optional line breakdown, a `restock`
  flag and its own receipt number in the shared series. The client UUID is unique: a retry
  returns the stored refund. Refunds are capped at `Σ payments − Σ refunds`, require an
  open shift, and cash refunds write a negative `cash_movements` row so reconciliation and
  reports include them automatically.
- **Rationale:** Master prompt §5 + BUSINESS_RULES invariants. Reversal-only ledgers keep
  financial history auditable; the shift link makes day reports correct without derived
  heuristics.
- **Status:** Approved

## D-041 — ESC/POS jobs use a durable local spool
- **Date:** 2026-12-02
- **Decision:** Each print request renders CP866 ESC/POS bytes for the configured 58/80 mm
  profile and writes them (plus a JSON manifest) to `<data_dir>/print_queue`, then attempts
  a RAW Windows spooler job when `printer.enabled`. Failures leave the job retryable and are
  reported per job; they never touch payment state. `auto_print` is called only after a
  newly created payment and is wrapped so a printer error cannot fail the sale.
- **Rationale:** An offline cafe must not lose a receipt because a printer was off; a spool
  file also makes reprints and support diagnostics possible without a database table.
- **Status:** Approved (physical printer verification still pending)

## D-042 — Payment history is a read-only projection
- **Date:** 2026-12-02
- **Decision:** `GET /payments` lists payments joined with method/order/table and the refunded
  amount per payment. It is filtered by business date, method and a free-text query; it
  never mutates data. `payments.created_by` is stored at payment time so history can show
  the cashier.
- **Rationale:** Master prompt §5 requires searchable payment history with cashier and
  refunds; denormalizing the actor avoids guessing from audit timestamps.
- **Status:** Approved

## D-043 — Russian and Uzbek UI, chosen in settings
- **Date:** 2026-12-02
- **Decision:** The interface ships two complete dictionaries (`ru`, `uz` in
  `desktop/src/i18n*.ts`). Russian remains the default; the language is selected in
  Настройки → Язык, persisted in the `language` setting and cached in localStorage for
  the login screen. Backend validation/error `detail` strings are Russian only.
- **Rationale:** The cafe staff work in Uzbek while the release language is Russian;
  one switch covers both without a per-screen rewrite. Amends D-037.
- **Status:** Approved (product directive)
