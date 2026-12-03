# CafePOS — Stage 0: Full Audit & Implementation Plan

**Date:** 2026-12-02
**Input:** `CafePOS — Master Implementation Prompt` (redesign, business modules, Windows release)
**Predecessor audit:** `docs/PROJECT_AUDIT.md` (Stage 2 security audit — still valid)
**Status:** Stage 0 complete. No code, schema or data was changed.

---

## 1. Executive Summary

The repository is **not greenfield**. Phases 0–3 and Stage 2 are delivered and
independently verified: a FastAPI + SQLite sidecar owns all business logic, a React +
TypeScript frontend consumes it, and a real test suite exists. The financial core
(payments, idempotency, shifts, ledger, audit, RBAC, backups) is solid and must be
preserved.

What is **missing** relative to the master prompt:

| Area | State |
|---|---|
| Modern premium UI | Partially restyled in Stage 3 plan only — screens still carry developer `Manba: GET …` hints and ad-hoc inline styles |
| Russian default language | ❌ UI is **Uzbek**; no i18n system at all (hardcoded strings) |
| Food photographs | ❌ `products.image_path` column exists but **no upload, no serving, no UI** |
| Cash-shift lifecycle | ✅ Open/close/adjustments/reconciliation exist; shift-close UI polish pending |
| Payment history & refunds | ❌ No refund endpoints/service; **no payment-history endpoint or screen** |
| Thermal printing | ❌ No ESC/POS builder, no print endpoint, no printer UI; print buttons disabled |
| Backup & restore | ✅ SQLite-safe backup/restore + manifests exist; scheduling UI pending |
| RBAC | ✅ Admin/owner enforced server-side (the prompt confirms **no cashier role**) |
| Offline Windows release | ❌ No `src-tauri/` shell, no installer, no CI packaging |
| Tests | ✅ 101 backend, 16 frontend; no tests for images/refunds/printing (not built) |

**Data safety:** the dev database `backend/data/cafepos.db` contains real rows
(4 users, 3 cafes, 11 products, 2 orders, 2 payments, 3 shifts, 74 audit rows,
5 categories). Nothing in this plan deletes or resets it. Alembic head is
`c3d8e5f1a920`; new work uses **new** migrations only.

---

## 2. Baseline Verification (executed 2026-12-02)

| Check | Command | Result |
|---|---|---|
| Backend suite | `PYTHONPATH=. .venv/bin/python -m pytest -q` | **101 passed**, 1 deprecation warning |
| TypeScript | `npx tsc --noEmit` | **0 errors** |
| Frontend tests | `npm test` | **16 passed** (4 files) |
| Alembic head | `select version_num from alembic_version` | `c3d8e5f1a920` |
| Live DB | sqlite read-only counts | users 4 · cafes 3 · products 11 · orders 2 · payments 2 · shifts 3 · audit 74 |

Not re-run in this stage (unchanged code): Playwright E2E, production build. They were
green at Stage 2.1 (`118.80 kB` gzip) and will be re-run at the end of Stage 1.

---

## 3. Repository Inventory

```
backend/  FastAPI sidecar
  app/api/v1/   15 routers: system, auth, admin, owner, tables, orders, catalog,
                inventory, expenses, reports, telegram, cash, settings, backups
  app/services/ 12 services (~2 900 LOC) — all business rules
  app/models/   11 model modules / 25 tables
  app/schemas/  one 732-line schema module
  alembic/      3 migrations (initial, multi-user auth, order discount reason)
  tests/        15 files, 101 tests (unit, api, integration incl. real-server races)
desktop/  React 19 + Vite 7 + TS
  src/pages/    18 screens
  src/components/  ui.tsx, layout.tsx, ReceiptPaper.tsx, ErrorBoundary, RequireAuth
  src/auth/     AuthContext (PIN session)
  src/lib/      api.ts (~700 LOC typed client), toast, connection, format, useApi
  tests          Vitest + RTL (4 files); Playwright (5 flows) against real backend
docs/     PROJECT_AUDIT, STAGE2_VERIFICATION, STAGE3_PLAN, OPEN_QUESTIONS, screenshots
root docs ARCHITECTURE, API_CONTRACT, DATABASE_SCHEMA, BUSINESS_RULES, DECISIONS, …
```

No `src-tauri/`, no `scripts/` build pipeline for the sidecar, no GitHub workflows.

---

## 4. Module-by-Module Reality Check

### 4.1 Implemented and trustworthy (preserve)
- **Money/quantity core** — integer minor units + milli-units, Decimal HALF_UP, no floats.
- **Orders** — open, items add/patch/void/restore, bill, resume, cancel, pay, totals snapshots,
  one-active-order-per-table partial unique index.
- **Payments** — client UUID idempotency, unique index, atomic conditional balance reservation
  (V-10 fix), server-computed change, under-tender rejection, non-cash change rejection.
- **Cash shifts** — one-open-shift partial index, open/close with counted vs expected and
  difference, adjustments in/out with required reason, immutable `cash_movements` ledger.
- **Audit** — real actor on all sensitive mutations; `payment.received` written once.
- **Auth/RBAC** — PBKDF2 PINs, hashed session tokens, expiry, revoke, login throttle/lockout,
  inactive-account enumeration fix; owner routes reject admin and the launch token alone.
- **Settings** — per-section allow-list, secret redaction, discount-PIN policy (4–12).
- **Backups** — `VACUUM INTO` snapshots, SHA-256 manifest, `PRAGMA integrity_check` restore,
  stale WAL/SHM handling, pre-migration backup, retention.
- **Inventory** — levels, movements, WAC, purchases, adjustments, low-stock.
- **Reports** — summary, products, cash, dashboard (server-computed).
- **Infra** — WAL/FK/busy_timeout pragmas, commit-before-response middleware, uniform errors.

### 4.2 Missing (must be built)
1. **Russian localization system** — zero i18n; every string is hardcoded Uzbek.
2. **Product images** — no multipart upload endpoint, no static file serving, no UI, no
   placeholder asset, no Windows-safe storage path.
3. **Refunds** — `Refund`/`RefundItem` models exist but are unused; no service, route or UI.
4. **Payment history** — no list endpoint and no screen (cashier, method, refunds, filters).
5. **Receipt printing** — no ESC/POS builder, no print/reprint endpoint, no printer config
   wiring, no print feedback.
6. **Shift-close UI polish** — logic exists; the dedicated closing screen and daily report
   presentation do not meet the prompt.
7. **Tauri shell / installer / Windows CI** — entirely absent.
8. **i18n-aware receipt text** and Russian receipt header/footer.

### 4.3 Divergent from the new prompt (must change)
| Item | Current | Required |
|---|---|---|
| UI language | Uzbek | **Russian default** |
| Navigation | 9 owner items incl. duplicate `/pos` + `/tables` + `/dashboard` | **7**: Касса, Заказы, Меню, Склад, Финансы, Отчёты, Настройки |
| Debug copy | `Manba: GET /api/v1/…` on Pos/Products | Remove all developer copy |
| Product presentation | text table, no images | photo grid, large cards, fallback art |
| Reports periods | summary/products/cash only | daily / weekly / monthly + refunds + expenses + cash reconciliation |
| Print buttons | disabled, labelled "Phase 9" | real printing or neutral "Скоро" |

---

## 5. Defects, Risks and Known Gaps

### 5.1 Still open from Stage 2 (carry-forward)
- **V-09** dialogs do not trap focus / restore focus.
- **V-13** F2/F9/+ keyboard hints rendered but unhandled.
- **V-07** `−0` can appear in reports.
- **V-08** clipped search placeholder at 1280.
- **C-04 / multi-cafe** owner dashboard aggregates globally; domain tables have no `cafe_id`.

### 5.2 Newly relevant risks for this programme
| ID | Risk | Level | Mitigation |
|---|---|---|---|
| N-01 | Windows installer cannot be built/verified on macOS (`D-003`) | **High** | Build on `windows-latest` CI or a Windows VM; macOS output is source-only |
| N-02 | Thermal printer model/connection unknown (`OPEN_QUESTIONS` #1) | **High** | Build against Windows queue RAW (`win32print`); 58/80 mm profiles; hardware test required on site |
| N-03 | No i18n ⇒ Russian rollout touches every screen | Medium | Central dictionary + `t()`; migrate screen by screen, keep tests green |
| N-04 | Image storage must survive reinstall + work offline | Medium | Store under the data dir (`images/products/`), serve via FastAPI, relative paths in DB |
| N-05 | Refund/restock affects COGS and shift reconciliation | Medium | Reversal ledger rows only; no deletes; explicit `restock` flag; audited |
| N-06 | Printing must never mutate payment state | Medium | Print is a separate read-only endpoint; failures return errors, never change orders |
| N-07 | Restore while app writes | Low | Existing stop-writes + move-aside + integrity check already implemented |

---

## 6. Decisions Resolved by the Master Prompt

These close previously open questions. Recorded in `DECISIONS.md` as D-035…D-039.

1. **Single-cafe product, no multi-tenancy.** → Keep the current schema; do **not** add
   `cafe_id` to domain tables. Admin cafe/owner management stays as account administration.
2. **No cashier account.** Roles remain `admin` + `cafe_owner`; owner operates the POS.
3. **Russian is the default and only shipping language.** → Build centralized i18n; remove
   Uzbek interface copy (keep DB seed names as content, not UI).
4. **Printing is in scope** (Stage 5), targeting Windows printer-queue RAW, 58/80 mm.
5. **Refunds are in scope** with a `restock` option and full audit trail.
6. **Offline Windows desktop is in scope** (Stage 8) via Tauri if the shell can be added
   without disturbing the current Vite app.

Remaining genuinely open (asked in §9): Windows build host, printer hardware for
verification, and refund restock default.

---

## 7. Staged Implementation Plan

Each stage ends with: changed-file summary, functional notes, DB changes, the relevant
tests **actually run**, remaining issues, and documentation updates. The next stage does
not start on a critical failure.

### Stage 1 — UI/UX redesign + Russian localization
1. Add `src/i18n/` with a typed Russian dictionary and `t()` helper; no hardcoded UI text.
2. Restyle tokens to the Stage 3 palette (`docs/STAGE3_PLAN.md §2`): warm paper, charcoal,
   one burnt-orange accent, Inter/system, tabular money, 4 px spacing rhythm, reduced motion.
3. Rebuild the shell: 216 px sidebar (icon rail < 1366), 7-item nav
   (Касса, Заказы, Меню, Склад, Финансы, Отчёты, Настройки) + role-aware admin section.
4. Redesign: Login, Tables/Заказы, Table order, Product selection, Checkout, Receipt,
   Cash shift, Reports, Expenses, Inventory, Products, Settings. Delete debug copy.
5. Add `Card`/`StatCard`/`DataTable`/`Modal` (focus trap + restore)/`Empty`/`Skeleton`
   components on tokens; remove inline-style drift.
6. Russian strings for nav, dashboard, forms, validation, toasts, errors, empty states,
   confirmations, receipts.
7. Tests: update RTL expectations, add nav/route + focus-trap tests, keep 101 backend green.
   Re-run Playwright and the four-viewport UI script; capture new screenshots.

**Acceptance:** Russian-only UI; 7-item nav; no debug strings; no horizontal overflow at
1280/1366/1440/1920; complete one cash sale with the keyboard; all existing tests green.

### Stage 2 — Food product image management
1. `POST /products/{id}/image` (multipart): JPG/JPEG/PNG/WEBP, size cap (e.g. 5 MB),
   magic-byte validation, re-encode/normalise, store under `<data_dir>/images/products/`.
2. `DELETE /products/{id}/image`; `PATCH` keeps/replaces `image_path`.
3. Serve images read-only (`GET /images/products/{file}`) with cache headers; no path
   traversal; absolute-safe path resolution for Windows installs.
4. Frontend: upload + preview + replace + remove in ProductEditor; photo grid in Products;
   large photo cards in Product selection; generated local fallback placeholder asset.
5. Migration only if storage metadata needs columns (column already exists).
6. Tests: upload validation (type/size/magic), traversal rejection, replace/remove,
   orphan cleanup, Windows-style path handling; RTL upload/preview test.

**Acceptance:** add/replace/remove a photo, see it on POS and menu grid, works offline
with no external host; fallback shown when absent.

### Stage 3 — Cash shift lifecycle (complete + polish)
1. Audit existing open/close/adjustments against prompt fields; add anything missing
   (e.g. explicit daily financial summary payload if absent).
2. Dedicated Russian shift screen: open (opening cash), live register (приход/расход,
   history), close (counted vs expected vs difference + required comment on mismatch),
   daily report.
3. Guard: one active shift (already DB-enforced), atomic close, closed shifts immutable,
   refunds included in reconciliation.
4. Tests: duplicate-open rejection, atomic close, difference sign, refund-in-reconciliation,
   post-close mutation rejection; component flow test.

**Acceptance:** full open → movements → close → report cycle matches the ledger; closed
shift cannot be altered.

### Stage 4 — Refunds & payment history
1. `refund_service`: full/partial, reason required, `restock` option, reversal cash
   movement, refund receipt number, idempotent by UUID, cannot exceed captured−refunded,
   ledger-derived outstanding, audited, no record deletion.
2. Routes: `POST /orders/{id}/refunds`, `GET /orders/{id}/refunds`,
   `GET /payments` (history with search/filter: date, method, status, cashier).
3. Frontend: История платежей screen + Возврат dialog (reason, amount/lines, restock),
   refund history per order.
4. Tests: over-refund rejected, duplicate refund idempotent, partial then full, restock
   movements, reconciliation effect, RBAC, concurrency.

**Acceptance:** payment history is searchable; refunds are auditable, idempotent and
cannot over-refund; shift reconciliation reflects refunds.

### Stage 5 — ESC/POS receipt printing
1. `receipts/escpos.py`: 58/80 mm profiles, Cyrillic code page handling, header/items/
   totals/payment/change/footer layout from settings.
2. `printer_service`: Windows queue RAW via `win32print` (guarded import), printer list,
   selected queue, connection/error result, configurable width.
3. Routes: `GET /orders/{id}/receipt` (existing payload extended), `POST /orders/{id}/print`
   (`sale|refund|reprint`), `POST /settings/printer/test`, `GET /printers`.
4. Frontend: auto-print after payment when configured, manual reprint, preview, printer
   selection, success/error feedback. Printing never marks an order paid.
5. Tests: payload layout per width, no mutation on print failure, replay safety, printer
   stub. Hardware verification documented as on-site.

**Acceptance:** receipt content matches the prompt; print failure cannot corrupt payment.

### Stage 6 — Backup & restore hardening
1. Verify existing backup/restore against prompt; add automatic schedule (interval +
   on shift close) and configurable backup location.
2. Backup file validation, restore confirmation/progress/error UI, keep original backup
   untouched, version compatibility check, include images.
3. Tests: scheduled backup, restore of images, incompatible-version refusal, corrupt file.

**Acceptance:** recover after power loss/hardware swap; images restored too.

### Stage 7 — RBAC & security hardening
1. Confirm and test admin vs owner route matrix; session state, cafe ownership, inactive
   cafe access, audited sensitive actions, PIN protections, no secrets in logs.
2. Add missing security tests and a route-matrix test.

**Acceptance:** every protected endpoint tested for both roles; no frontend-only gating.

### Stage 8 — Offline Windows desktop (Tauri)
1. Add `src-tauri/` shell: spawn/supervise sidecar, per-launch token, handshake, single
   instance, graceful shutdown, restart backoff.
2. PyInstaller onedir sidecar; bundle frontend as static assets; data dir under
   `%LOCALAPPDATA%\CafePOS\`.
3. NSIS `.exe` installer; migrations on start; offline verification; backup/restore.
4. CI on `windows-latest`; fresh-install + restart-persistence + offline test script.

**Acceptance:** clean Windows machine installs and runs fully offline; data survives
restart; installer verified. **Requires a Windows build host / CI (see §9).**

### Stage 9 — Full regression & release
1. Full backend + frontend + desktop suites; fresh-install and upgrade paths; docs and
   release notes; version bump.

---

## 8. Data & Migration Policy for All Stages

- Never reset or delete the database; never rewrite applied migrations.
- New schema changes = new Alembic revision, preceded by the existing pre-migration backup.
- Images live beside the DB in the data dir; DB stores relative paths.
- Financial rows are append-only; corrections are reversals.
- Any destructive/ambiguous data decision stops and asks before executing.

---

## 9. What I Need From You (blocking for later stages only)

1. **Windows build host (Stage 8).** Tauri/PyInstaller installers cannot be produced or
   verified from this macOS machine. Options: a GitHub Actions `windows-latest` workflow,
   or a Windows VM/PC. Stage 8 acceptance depends on this.
2. **Printer hardware (Stage 5 verification).** Exact model + connection, and 58 vs 80 mm.
   I can implement and unit-test the ESC/POS + queue path without hardware; the physical
   print test must happen on site.
3. **Refund restock default.** Default items back to stock on refund, or off unless
   explicitly selected? (Proposed default: **off**, operator ticks "вернуть на склад".)

None of these block Stages 1–4.

---

## 10. Documentation Actions Taken in Stage 0

- This document (`docs/STAGE0_AUDIT_AND_PLAN.md`).
- `DECISIONS.md`: D-035…D-039 record the master-prompt resolutions.
- `TASKS.md`: Stage 0 checklist + staged board.
- `PROJECT_STATUS.md`: Stage 0 entry and revised gate.
- `CHANGELOG.md`: Stage 0 audit entry.
