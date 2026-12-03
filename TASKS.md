# CafePOS — Task Board

Phase-level tasks. Detailed task lists are created at the start of each phase and
checked off as completed.

## Phase 0 — Discovery ✅
- [x] Inspect repository (empty)
- [x] Inspect dev environment (toolchains)
- [x] Verify Windows target requirements
- [x] Check Tauri prerequisites
- [x] Check Python/Node versions
- [x] Identify printer connection handling
- [x] Write DISCOVERY.md + tracking files
- [x] Await approval

## Phase 1 — Architecture ✅
- [x] Define system architecture + folder layout (ARCHITECTURE.md)
- [x] Define DB entities/relationships + ER diagram (DATABASE_SCHEMA.md)
- [x] Define API contract (API_CONTRACT.md)
- [x] Define business rules + financial formulas (BUSINESS_RULES.md)
- [x] Define backup/restore strategy (BUSINESS_RULES.md §9)
- [x] Define sidecar lifecycle protocol (ARCHITECTURE.md §4)
- [x] Review target hardware compatibility (ARCHITECTURE.md §7)

## Phase 2 — UI/UX ✅
- [x] Design system (DESIGN_SYSTEM.md)
- [x] Component library (components/ui.tsx, layout.tsx, ReceiptPaper.tsx)
- [x] All screens at 1366×768 (15 routes)
- [x] Layout audit (no overflow, no console errors)
- [x] Screenshot evidence (docs/screenshots/, 15 PNGs)
- [x] Production build verification (109 KB gzip)

## Phase 3 — Backend Foundation ✅
- [x] DB config + migrations (Alembic): WAL/FK/busy_timeout pragmas, initial schema + seed, pre-migration backup, idempotent upgrade
- [x] Domain models (10 modules / 25 tables incl. ledger and outbox tables)
- [x] Core helpers: money (Decimal/HALF_UP), time (Asia/Bishkek business date), security (token/PIN), errors, counters
- [x] Services: catalog, recipes, tables, cash shifts, settings, backups, audit, daily totals
- [x] API layer: token auth, uniform error model, OpenAPI at /openapi.json
- [x] Endpoints: health/shutdown/bootstrap/about/audit, tables, categories/products/recipes, cash-shifts/cash-register, settings, backups
- [x] Tests: 38 pytest (unit money, API contracts/validation, migration integration) — all green
- [x] Documentation updated (PROJECT_STATUS, CHANGELOG, DECISIONS, BUSINESS_RULES WAC amendment)

## Stage 2 — Security & Financial Integrity ✅ Verified + Stage 2.1 fixes (2026-12-02)
- [x] C-01 session-bound POS/finance/settings/backup routes (owner role) + RBAC tests
- [x] H-01 real audit actor in audit log and ledgers
- [x] C-02 payment UUID idempotency (unique DB index, replay returns stored result)
- [x] C-03 `received_minor` + server-computed change, under-tender rejected
- [x] C-06 discount PIN enforced server-side
- [x] H-08 login throttle and temporary lockout
- [x] H-11 settings per-section allow-list (unknown keys/`pin_hash` rejected)
- [x] H-03 centralized 401 handling in the API client
- [x] H-09 app error boundary, real health status, offline banner
- [x] H-05 toast manager rebuild (queue/dedupe/severity/pause/ARIA/cleanup)
- [x] H-02 remove fake printing-success toasts (print disabled until Phase 9)
- [x] H-06 real business clock and Telegram configuration status
- [x] Frontend payment/discount payloads updated together with the API
- [x] Docs: audit, decisions D-025…D-029, contract, changelog, status, open questions
- [x] Re-verified independently: 80 pytest, ruff clean, tsc clean, 16 Vitest, 5 Playwright (real backend), 73 screenshots, 0 overflow/console errors
- [x] **V-10 (Critical): atomic conditional balance reservation + ledger re-check in `pay()`**; real-server races (20 natural + 10 forced contention) → one 201 + one 409, 0 overpaid, 1 payment/cash movement/receipt/audit per order
- [x] **V-11 (Medium): shared 4–12 character `validate_discount_pin` policy** for settings and `DiscountIn`; boundary, trim, clear, legacy-config and save→authorize tests
- [x] **V-12 (Medium): audit `payment.received` only when a payment row is inserted**; replay returns the original receipt and adds no audit row
- [x] **V-06: allocate the receipt counter only after the reservation/replay check**; an 8-way same-UUID burst advances it by exactly 1
- [x] New regression suites: `backend/tests/api/test_stage21_pin_and_audit.py` and `backend/tests/integration/test_payment_concurrency.py` (real uvicorn + SQLite write-lock contention)
- [x] **V-14 (High): commit the request transaction before the response is sent**; deterministic ASGI tests read from a separate connection at `http.response.start`; the intermittent create-order-then-add-item 404 is gone (10 consecutive concurrency runs)
- [x] Stage 2.1 verification: **101 pytest**, ruff clean, `alembic check` clean, tsc clean, 16 Vitest, 5 Playwright, build 118.80 kB gzip
- [ ] **V-13 (Medium): implement or remove the advertised F2/F9/+ shortcuts** (Stage 3 keyboard work)
- [ ] V-06 policy: decide whether failed prints/refunds may skip receipt numbers (`OPEN_QUESTIONS` #4)
- [ ] V-04: cashier role decision (`OPEN_QUESTIONS` #7)

## Phase 4 — Core POS 🚧
- [x] Orders, items, bill, pay, receipt, cash shifts (Stage 2 hardened)
- [x] Refunds (service + routes + UI, idempotent, restock)
- [x] Payment history endpoint + screen; receipt preview/reprint queue
- [ ] Table/category/payment-method management UI
- [ ] Keyboard shortcuts, shortcuts overlay
- [ ] Acceptance: 17-step E2E on real API (Phase 8)

## Phase 5 — Inventory & Recipes 🚧
## Phase 6 — Finance 🚧
## Phase 7 — Telegram 🚧
## Phase 8 — QA ⏳
## Phase 9 — Windows Packaging ⏳

## Stage 0 — Full Audit & Implementation Plan ✅ (2026-12-02)
- [x] Re-read all root docs + `docs/PROJECT_AUDIT.md`, `STAGE2_VERIFICATION.md`, `STAGE3_PLAN.md`, `OPEN_QUESTIONS.md`
- [x] Inventory backend (15 routers, 12 services, 25 tables, 3 migrations) and frontend (18 pages)
- [x] Establish baseline: 101 pytest, 16 Vitest, tsc clean; alembic head `c3d8e5f1a920`
- [x] Inspect live DB and record row counts (data must be preserved)
- [x] Map master-prompt modules to implemented / missing / divergent
- [x] Record unresolved defects (V-07, V-08, V-09, V-13) and new risks (N-01…N-07)
- [x] Write `docs/STAGE0_AUDIT_AND_PLAN.md` with Stages 1–9, tests and acceptance
- [x] Record decisions D-035…D-039 (single-cafe, two roles, Russian, local images, print isolation)
- [x] Update PROJECT_STATUS, CHANGELOG, TASKS
- [ ] Await Windows build host + printer hardware details (Stages 5 and 8 only)

### Stage board (from master prompt)
- [x] Stage 1 — UI/UX redesign + Russian localization
- [x] Stage 2 — Food product image management
- [x] Stage 3 — Cash shift lifecycle (polish + verify)
- [x] Stage 4 — Refunds & payment history
- [x] Stage 5 — ESC/POS receipt printing
- [x] Stage 6 — Backup & restore hardening
- [x] Stage 7 — RBAC & security hardening
- [ ] Stage 8 — Offline Windows desktop (Tauri + installer) — **blocked on a Windows build host**
- [ ] Stage 9 — Full regression & release — local suites green; installer E2E pending
