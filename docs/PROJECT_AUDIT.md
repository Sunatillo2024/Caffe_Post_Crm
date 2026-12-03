# CafePOS — Technical Audit & Prioritized Plan

> **Stage 1 deliverable.** Written after inspecting the actual repository, not the
> documentation. Date: 2026-12-02. Baseline: `main`, working tree (Phase 4–7 code is
> **uncommitted**).
>
> Verdict: the backend foundation is solid and well tested, but the product is **not**
> production-ready. Three classes of problems block it: (1) POS/finance/settings APIs
> are not bound to a user session and skip authorization rules; (2) money-moving
> operations are not idempotent and trust client-computed cash change; (3) the desktop
> shell (Tauri) does not exist, so the "offline desktop app" is still a Vite web app on
> a relative `/api` origin with a hardcoded dev token.

---

## 1. How this audit was performed

| Check | Command | Actual result |
|---|---|---|
| Backend tests | `cd backend && PYTHONPATH=. .venv/bin/pytest` | **64 passed**, 1 warning, ~15 s |
| Backend lint | `.venv/bin/ruff check app tests` | **All checks passed** |
| Migration head | `PYTHONPATH=. .venv/bin/alembic heads` | `c3d8e5f1a920` (single head) |
| Frontend types | `cd desktop && npx tsc --noEmit` | 0 errors |
| Frontend build | `npm run build` | 409.33 kB JS / **116.89 kB gzip**, 16.84 kB CSS |
| Frontend lint | — | **does not exist** (no ESLint config, no `lint` script) |
| Frontend tests | — | **do not exist** (no Vitest, no Playwright tests; only a screenshot script) |
| Tauri shell | `find . -name Cargo.toml` | **none** — `src-tauri/` does not exist |
| Docs | `ls docs/` | only `screenshots/` (15 PNGs); `PROJECT_AUDIT.md` was missing |
| Route count | grep `@router.*` | ~60 route declarations |
| DB isolation | `app/models/tables.py`, `auth_service.owner_dashboard` | tables/orders/products have **no `cafe_id`** |

Inspection coverage: all routers, all services, all ORM models, migrations, schemas,
all 15 frontend pages, `lib/api.ts`, `lib/useApi.ts`, `lib/toast.tsx`, layout,
tokens/base CSS, tests, scripts, and the tracking docs.

### 1.1 Stage 2 status (2026-12-02)

Fixed and verified: **C-01, C-02, C-03, C-06, H-01, H-03, H-05, H-08, H-09, H-11**;
**H-02** partially (fake print success removed, print disabled until Phase 9);
**H-06** (live clock, real server/Telegram configuration status).

Still open from this report: **C-04** (needs the multi-cafe decision), **C-05**, **H-04**
(remaining Phase 4 endpoints), **H-07**, **H-10**, **H-12** and all Medium/Low items.
Frontend tests now exist (16 Vitest + 5 Playwright on a real backend).

**Correction from the independent re-verification (2026-12-02):** C-02 was only fixed
for **same-UUID** replay. Two **different** UUIDs submitted concurrently both passed
the outstanding check and overpaid the order (V-10, Critical); the Stage 2 test matrix
did not cover that case. **Stage 2.1 fixed it:** `pay()` reserves the balance with an
atomic conditional `UPDATE`, re-reads the ledger and keeps the unique-UUID insert.
Real-server races now return one 201 + one 409 with no overpayment, one cash movement,
one receipt and one audit row per payment. See `docs/STAGE2_VERIFICATION.md` §8. C-02
is now fully closed for distinct-UUID concurrency; V-05 (UUID format) remains Low.
Stress-testing that fix also exposed **V-14 (High)**: the request transaction was
committed after the response, so a follow-up request could miss the new row. It is
fixed by a response-boundary commit; see `docs/STAGE2_VERIFICATION.md` §8.7.

Correction: `GET /tables/{id}/orders` **is implemented** (`api/v1/tables.py`); the
matrix row below marked it missing. The remaining Phase 4 gaps are refunds, payment
history, explicit close, receipt preview and print.

---

## 2. Actual state vs. documented state

| Phase | Documented (`PROJECT_STATUS.md`) | Reality |
|---|---|---|
| 0–3 | ✅ Complete | ✅ Matches (except test count: docs say 38, actual 64) |
| 4 Core POS | ⏳ Not started | ⚠️ **Implemented but uncommitted and unapproved**: orders, payments, receipts, cash shifts, frontend pages, 11 tests |
| 5 Inventory & recipes | ⏳ Not started | ⚠️ **Partially implemented**: levels, movements, purchases with WAC, adjustments; no suppliers/valuation/image APIs, no recipe UI |
| 6 Finance | ⏳ Not started | ⚠️ **Partially implemented**: expenses, cash report, product report, summary; missing 5 report endpoints, expense edit, audit UI |
| 7 Telegram | ⏳ Not started | ⚠️ **Partial**: settings + outbox rows + logs; no bot worker/scheduler, so nothing is ever delivered |
| 8 QA | ⏳ Not started | ⚠️ No frontend tests, no E2E, no lint |
| 9 Windows packaging | ⏳ Not started | ⚠️ No Tauri crate, no sidecar spawn, no installer — the desktop product does not exist yet |

`TASKS.md`, `CHANGELOG.md`, `DECISIONS.md`, and the "Current Gate" paragraph still
describe the Phase 3 state. There are **no decisions recorded for Phases 4–7**.

---

## 3. Endpoint reality vs. `API_CONTRACT.md`

### 3.1 Implemented (verified from the routers)

`GET /health`, `POST /shutdown`, `GET /bootstrap`, `GET /about`, `GET /audit`;
`GET/POST/PATCH /categories`, `GET/POST/PATCH /products`, `GET/PUT /products/{id}/recipe`;
`GET /tables`, `GET/PUT /tables/{id}`; `POST /tables/{id}/orders`, `GET /orders`,
`GET /orders/{id}`, item add/edit/void/restore, discount `POST`/`DELETE`, `/bill`,
`/resume`, `/cancel`, `POST /orders/{id}/payments`, `GET /receipts/latest`,
`GET /receipts/{n}`; `GET /payment-methods`; cash-shifts current/open/close/list/detail,
`GET /cash-register`, `POST /cash-register/adjustments`; `GET /inventory/levels`,
`GET /inventory/movements`, `POST /inventory/purchases`, `POST /inventory/adjustments`;
expense categories/list/create; `GET /reports/summary|products|cash`; `GET /dashboard`;
telegram settings/outbox/logs/test; settings get/put per section; backups list/create/restore;
auth login/logout/me; admin stats/cafes/users/owners; owner dashboard/cafe.

### 3.2 Missing or divergent from the contract

| Contract item | Reality | Needed by |
|---|---|---|
| `POST /orders` (uuid idempotent) | only `POST /tables/{id}/orders`, no body/uuid | Phase 4 |
| `GET /tables/{id}/orders` (history) | ✅ implemented (`tables.py`) — corrected after Stage 1 | Phase 4 |
| `POST /orders/{id}/close` (explicit finalize) | finalize happens implicitly inside `pay` | Phase 4 |
| `GET /orders/{id}/payments` | **missing** | Phase 4 |
| `POST /orders/{id}/refunds`, `GET /orders/{id}/refunds` | models `Refund`/`RefundItem` exist, **no service and no routes** | Phase 4 |
| `GET /orders/{id}/receipt` (preview), `POST /orders/{id}/print` | **missing** | Phase 4/9 |
| `POST /orders/{id}/discount/remove` | implemented as `DELETE /orders/{id}/discount` | Phase 4 (contract update) |
| `POST /orders/{id}/request-bill` | implemented as `/bill` | Phase 4 (contract update) |
| `GET /inventory` | implemented as `/inventory/levels` | Phase 5 |
| `GET /inventory/valuation` | **missing** (frontend recomputes in the browser) | Phase 5 |
| `GET/POST /suppliers`, `GET /purchases` | **missing** (purchase create exists only under `/inventory/purchases` and takes a free-text supplier name) | Phase 5 |
| `POST /products/{id}/image` | **missing** | Phase 5 |
| `PATCH /expenses/{id}` | **missing** | Phase 6 |
| `GET /reports/daily|weekly|monthly|sales|inventory|profit` | **missing** (only the 3 aggregate endpoints exist) | Phase 6 |
| `POST /telegram/report-now`, `GET /telegram/delivery-log` | **missing** | Phase 7 |
| `POST /settings/printer/test` | **missing** | Phase 9 |
| `POST /orders/{id}/payments` contract body | uses `change_minor` (client-computed), contract says `received_minor` | Phase 4, financial |

---

## 4. Findings

Severity: **C**ritical / **H**igh / **M**edium / **L**ow. "Phase" is where the fix belongs.

### Critical

**C-01 — POS, finance, settings and backup routes are not bound to a user session**
- **Location:** `backend/app/api/v1/orders.py:26`, `cash.py`, `catalog.py`, `tables.py`,
  `inventory.py`, `expenses.py`, `reports.py`, `telegram.py`, `settings.py:17`,
  `backups.py:18` — every one declares only `dependencies=[Depends(require_token)]`.
  Only `admin.py`, `owner.py`, and `auth.py` use `current_user` / `require_role`.
- **Why it is a problem:** the PIN login and role model are decorative for the cashier
  surface. Any local process that obtains the launch token (which in development is the
  hardcoded `dev-token` in the JS bundle) can take payments, void lines, change the
  discount PIN, rewrite settings, or restore a backup. It also makes the audit trail
  useless, because the server does not know who acted.
- **Fix:** make `current_user` a dependency of the cafe-owner surface (all of the
  routers above except `system`/`auth`), scope queries to `user.cafe_id`, keep
  `require_admin` for `/admin/*`, and add 401/403 tests per router.
- **Phase:** 4 (before any further POS work).

**C-02 — Payments are not idempotent**
- **Location:** `backend/app/schemas/schemas.py:436` (`PaymentIn` has no `uuid`);
  `backend/app/services/order_service.py:426–470` generates a **new** `uuid4()` for
  every request.
- **Why:** a retry, a double-click, or a sidecar timeout after commit creates a second
  payment, a second cash movement, and consumes the next receipt number. The contract
  explicitly requires UUID idempotency for payments (and refunds/expenses).
- **Fix:** accept `uuid` in `PaymentIn`, look up an existing payment by it and return
  the stored result, add a unique index on `payments.uuid`, and test "same uuid twice →
  one payment, same receipt".
- **Phase:** 4.

**C-03 — Cash change is decided by the client**
- **Location:** `PaymentIn.change_minor` (`schemas.py:437`), used as-is in
  `order_service.pay` (`:453–:470`); `Checkout.tsx` computes `change` and sends it.
- **Why:** the server only checks `change_minor <= amount_minor`. A cashier (or a
  modified bundle) can record any change, so the cash drawer ledger no longer
  reconciles with cash actually counted at shift close. `BUSINESS_RULES` requires the
  server to compute change.
- **Fix:** replace `change_minor` with `received_minor`; for cash require
  `received_minor >= amount_minor`, compute `change = received − amount` server-side,
  ignore/reject a client `change_minor`, and add tests for over/under-tender.
- **Phase:** 4.

**C-04 — Multi-cafe data isolation is broken (or the admin model is fictional)**
- **Location:** `backend/app/models/tables.py` (no `cafe_id`), and the same for
  `products`, `categories`, `orders`, `expenses`; `auth_service.py:266–302`
  ("scoped strictly to the cafe" docstring) actually queries **all** orders, all
  products, and all daily totals.
- **Why:** `admin` can create cafes and bind owners (`users.cafe_id`), but no business
  row references a cafe. Two owners therefore see each other's dashboard, products, and
  sales, and the admin "total revenue" is global by accident. Either every row must
  carry `cafe_id`, or the admin multi-cafe feature must be removed from the product and
  the docs.
- **Fix:** decide the model (recommended: `cafe_id` on all business tables + scoped
  queries + migration + tests), or remove cafe management from the MVP and document a
  single-cafe install.
- **Phase:** 4 (decision + schema), 6/7 for scoped reporting.

**C-05 — The desktop product does not exist yet (no Tauri shell)**
- **Location:** repository root; `desktop/` has no `src-tauri/`, no `Cargo.toml`, no
  sidecar spawn, no token injection. `desktop/src/lib/api.ts:9` defaults to the relative
  `/api/v1` (Vite proxy only) and `:11` falls back to `dev-token`.
- **Why:** loaded from a production `file://`/`tauri://` origin, `/api/v1` cannot reach
  the Python sidecar; the token fallback is a security hole; nothing starts or watches
  the sidecar, and nothing restarts it after a crash/restore. The app cannot be shipped
  on Windows in this state.
- **Fix:** Phase 9 work: Tauri 2 crate, sidecar spawn + `{"event":"ready","port"}` parse,
  token injection, absolute base URL from the parsed port, health watch, graceful
  shutdown, installer + CI.
- **Phase:** 9 (must be designed in Phase 4's API client, implemented in 9).

**C-06 — Discount authorization is not enforced**
- **Location:** `backend/app/services/order_service.py:281–294` (`set_discount`),
  `schemas.py` `DiscountIn` (no `pin`), while
  `settings_service.py:21` stores `discount_pin_enabled` and `pin_hash`.
- **Why:** `BUSINESS_RULES` requires an authorized discount; today any caller can set
  any discount up to the subtotal. The settings exist and are shown in the UI, but are
  never consulted.
- **Fix:** when `discount_pin_enabled`, require `pin` and verify it against
  `settings.pos.pin_hash`; reject with `DISCOUNT_PIN_REQUIRED`/`INVALID_PIN`; audit both
  success and failure; add tests.
- **Phase:** 4.

### High

**H-01 — Audit actors are hardcoded**
- **Location:** `order_service._finalize_stock` and `pay` (`created_by="cashier"`),
  `cash_service.open_shift`/movements (`created_by="cashier"`), expenses; refunds would
  inherit the same pattern.
- **Why:** "immutable financial history with audit records" is only half true — the
  actor is always the same string, so the owner cannot tell who voided, discounted, or
  took cash.
- **Fix:** store `user_id`/username from the authenticated session in every movement,
  audit payload, order and payment; display it in the UI.
- **Phase:** 4.

**H-02 — Printing is simulated in the UI**
- **Location:** `desktop/src/pages/Checkout.tsx:232`, `ReceiptPreview.tsx:22`,
  `TableOrder.tsx:178` show a success toast ("Chek printerni jo'natildi" and similar)
  without any API call.
- **Why:** the cashier believes a receipt printed when nothing happened; the fake
  success also contradicts the "no fake data in production" rule.
- **Fix:** remove the fake toasts and label the action as unavailable until the print
  endpoint and queue exist (Phase 9), or implement `POST /orders/{id}/print` +
  `GET /orders/{id}/receipt` now and wire the UI in Phase 4.
- **Phase:** 4 (remove) / 9 (implement).

**H-03 — No global session-expiry handling**
- **Location:** `desktop/src/lib/api.ts` (`request` throws on 401), `AuthContext.tsx`
  (validates only on mount), `useApi.ts` (shows the error inline).
- **Why:** when a session expires (12 h TTL) the cashier stays on the POS screen and
  every action fails with "Sessiya yaroqsiz — qayta kiring" toasts; there is no
  redirect to `/login`, no single place to clear the token, no re-auth prompt.
- **Fix:** a `401` interceptor that clears the session token, notifies the auth
  context, and routes to `/login` with a "session expired" notice; test it.
- **Phase:** 4.

**H-04 — Phase 4 contract surface is incomplete**
- **Location:** section 3.2 above.
- **Why:** refunds cannot be recorded (model exists, no route), receipt preview/print
  are missing, and there is no explicit finalize step, so the frontend cannot implement
  the documented refund/print flows at all. Table order history *is* implemented
  (`GET /tables/{id}/orders`), contrary to the first draft of this report.
- **Fix:** implement `POST /orders`, `GET /orders/{id}/payments`, `POST/GET
  /orders/{id}/refunds`, `GET /orders/{id}/receipt`, `POST /orders/{id}/print` (queue),
  and either `POST /orders/{id}/close` or formally amend the contract to state that
  payment finalizes the order.
- **Phase:** 4.

**H-05 — Notification system violates the spec**
- **Location:** `desktop/src/lib/toast.tsx:32` (one 4.5 s timeout for both kinds,
  timer never cleared), `components/ui.tsx` `Toasts` (no cap, no dedupe, no close
  button, no `role`/`aria-live`), `styles/base.css` `.toasts` (bottom-right stack).
- **Why:** toasts accumulate over the POS controls and cover the payment actions; the
  same error repeated per click stacks up; success and error are indistinguishable in
  lifetime; no accessible announcement; leaked timers after unmount.
- **Fix:** max 3 visible, dedupe by `kind+text`, success 3 s / error 6 s / critical
  persistent with close, pause on hover, progress bar, manual dismiss, cleanup on
  unmount, `role="status"`/`aria-live="polite"` and `role="alert"` for errors, top-right
  placement away from the checkout panel.
- **Phase:** 2/3.

**H-06 — Topbar shows a hardcoded date and a fake connection state**
- **Location:** `desktop/src/components/layout.tsx:114` (`01-dekabr, 2026`), `:108`
  (`Telegram: oflayn` static).
- **Why:** the cashier is shown a fixed date and a permanent "offline" chip unrelated
  to reality; there is no real backend/Telegram status anywhere in the app.
- **Fix:** live clock/date from `Intl`/business timezone, real health/Telegram state
  from `/health` + `/telegram/settings` (polled with visibility pause), and a
  connection indicator component.
- **Phase:** 3/4.

**H-07 — Inventory valuation is rendered with the quantity formatter**
- **Location:** `desktop/src/pages/Inventory.tsx:52` — `formatQty(valuation)` where
  `valuation = Σ value_minor`.
- **Why:** `formatQty` divides by 1000, so the stock value is shown 1000× too small and
  with the wrong decimal style ("28,195" instead of "28 195,00 so'm"). It is a money
  value rendered as a quantity, exactly the class of error the design rules forbid.
- **Fix:** `formatMoney(totalValuationMinor)` and, preferably, fetch
  `GET /inventory/valuation` so the server owns the aggregation.
- **Phase:** 5.

**H-08 — No PIN throttling/lockout**
- **Location:** `backend/app/services/auth_service.py:96–103`.
- **Why:** a 4-digit PIN has 10 000 combinations; unlimited attempts on a local
  endpoint are trivially brute-forced, and no failed attempt is recorded. Multi-user
  accountability is therefore weak.
- **Fix:** per-user (and global) attempt counter with exponential backoff / temporary
  lockout, audit of failures, and tests.
- **Phase:** 4.

**H-09 — No error boundary or backend-unavailable UX**
- **Location:** `desktop/src/App.tsx` (no boundary), `useApi.ts` (errors only per page),
  `api.ts` (`NETWORK_ERROR` string only).
- **Why:** any render exception blanks the whole shell; a stopped/starting sidecar
  leaves each page with an unrelated red text and no global "server not running, retry"
  state, which is the most common failure on a shop PC.
- **Fix:** app-level error boundary with recovery, a connection banner with retry, and
  a startup/sidecar status model.
- **Phase:** 4/8.

**H-10 — Advertised keyboard shortcuts do not exist**
- **Location:** `TableOrder.tsx` ("F9 To'lov · + Qo'shish"), `ProductSelection.tsx`
  ("F2 Qidiruv"), `Checkout.tsx` ("F9 Tasdiqlash · Esc Orqaga").
- **Why:** the hints are false, and a cashier working at speed will hit keys that do
  nothing. No global key handler exists in the app.
- **Fix:** a single `useShortcuts` hook scoped to POS screens, with text-input guards,
  `F2` focus search, `F9` primary action, `Esc` back/close, `+` add, and a help
  overlay.
- **Phase:** 4.

**H-11 — Settings accept arbitrary keys, including `pin_hash`**
- **Location:** `backend/app/services/settings_service.py:45–62` — `set_section` merges
  whatever dict it receives; only the `pin` key is converted to a hash.
- **Why:** a caller can write `pin_hash` directly (any string, or `null` to disable the
  discount PIN), store unbounded payloads, and mutate keys the UI never validates.
  Combined with C-01, this is a privilege escalation.
- **Fix:** per-section Pydantic validation with an allow-list of keys and types;
  reject unknown fields; keep secret handling write-only.
- **Phase:** 4.

**H-12 — Fake/incomplete data in the UI contradicts the product promise**
- **Location:** `Inventory.tsx` (client-side valuation), `Reports.tsx` expense total
  computed as raw `Σ / 100` (no `formatMoney`, no server total), `Checkout.tsx` receipt
  display, `TableOrder.tsx` receipt button.
- **Why:** even where the API is real, some numbers shown to the owner are computed in
  the browser with different rules from `BUSINESS_RULES §7`, so the UI and the backend
  disagree.
- **Fix:** every financial figure from `report_service`/`inventory_service`; the
  frontend only formats.
- **Phase:** 5/6.

### Medium

**M-01 — No responsive layout**
- **Location:** `desktop/src/styles/base.css` — **zero `@media` rules**; `Tables.tsx`
  uses `repeat(5, 1fr)`, `Pos.tsx` `repeat(3, 1fr)`, `TableOrder.tsx` `1fr 350px`,
  `Checkout.tsx` `1fr 420px`, `ProductSelection.tsx` `1fr 300px`.
- **Why:** at 1280×720 with the 218 px sidebar, table cards are ~190 px wide and the
  inner avatar + name + badge row clips long names; fixed side panels leave the product
  grid cramped. Requirement: 1280/1366/1440/1920 without overflow.
- **Fix:** `repeat(auto-fit, minmax(180px, 1fr))`, collapsible order panel below
  1366 px, and breakpoint tokens; add Playwright screenshots at all four sizes.
- **Phase:** 3.

**M-02 — Design handled with inline styles instead of tokens/classes**
- **Location:** all pages (e.g. `Tables.tsx`, `ProductSelection.tsx`, `Pos.tsx`,
  `CashShift.tsx`) use `style={{...}}` for layout, colors, borders, hover handlers.
- **Why:** the visual system cannot be changed centrally, states drift between screens,
  hover is implemented with JS painting, and dark/comfort variants are impossible. It
  is also the main reason the UI feels repetitive: every page re-invents cards.
- **Fix:** page/section primitives (`Page`, `SectionCard`, `Toolbar`, `DataTable`,
  `Kpi`, `Tabs`, `Dock`) in CSS modules/classes; remove inline styling.
- **Phase:** 3.

**M-03 — Dialog accessibility and destructive-flow safety**
- **Location:** `components/ui.tsx` `Modal` (`modal-backdrop` closes on mouse-down).
- **Why:** no `role="dialog"`, no `aria-modal`, no focus trap/restore, no labelled
  title; clicking outside silently discards "Smenani yopish", "Buyurtmani bekor
  qilish", or the receipt confirmation.
- **Fix:** one `Dialog` primitive with focus trap, initial focus, `Escape` and
  `aria-labelledby`; destructive dialogs must not close on backdrop; add `Confirm`.
- **Phase:** 3.

**M-04 — `useApi` cannot cancel, keeps stale data, and has no cache**
- **Location:** `desktop/src/lib/useApi.ts:14–50`.
- **Why:** switching period/product/table keeps the previous data until the new
  response arrives (no `data` reset), in-flight requests are not aborted, every
  dependency change shows a full-screen loading state, and there is no request
  de-duplication. In React StrictMode dev it double-fetches.
- **Fix:** `AbortController`, reset-on-key-change option, `keepPreviousData`, and an
  optional TTL cache/mutation helper.
- **Phase:** 4.

**M-05 — Occupancy is stale; no polling on POS screens**
- **Location:** `Tables.tsx` (manual refresh only), `layout.tsx:37` (only the shift is
  polled every 60 s).
- **Why:** after another terminal/user pays, table cards stay wrong until manual
  reload; the POS hub likewise. On a single-terminal shop this is mostly cosmetic, but
  the shift chip and tables disagree after a close.
- **Fix:** opt-in polling on `/tables` + `/pos` with visibility pause and a subtle
  "last updated" label; reload on window focus.
- **Phase:** 4.

**M-06 — No unsaved-changes protection**
- **Location:** `ProductEditor.tsx`, `AppSettings.tsx`, `TelegramSettings.tsx`.
- **Why:** a mistyped route or a browser refresh silently loses a product/settings
  edit; a cashier can also navigate away from a half-filled expense form.
- **Fix:** dirty-form guard with an in-app confirm, plus `beforeunload` where the shell
  allows it.
- **Phase:** 4/5.

**M-07 — Displayed timestamps use the device timezone**
- **Location:** `desktop/src/lib/format.ts` `formatDate`/`formatDateTime`/`todayLabel`
  use the browser's local time; the backend is fixed to `Asia/Bishkek` (`core/time.py`).
- **Why:** on a Windows PC configured for another timezone, order/receipt times and
  "today" disagree with the server's business date; the 00:00 rollover boundary is
  especially easy to get wrong.
- **Fix:** use `Intl.DateTimeFormat("ru-RU", { timeZone: "Asia/Bishkek" })` and label the
  business date from the server.
- **Phase:** 3.

**M-08 — No pagination for history screens**
- **Location:** `Inventory.tsx` (movements limit 100), `Orders` list (limit 50),
  `Reports.tsx` (expenses 200), `/audit` unused by the UI.
- **Why:** the tables grow forever; the owner cannot reach older records, and loading
  large lists on an i5/8 GB machine will degrade over months.
- **Fix:** cursor/offset pagination in the API and `DataTable` pagination in the UI,
  with date filters.
- **Phase:** 4/5/6.

**M-09 — Toast context re-renders every page**
- **Location:** `desktop/src/lib/toast.tsx` `useMemo(..., [toasts, toast, dismiss])`.
- **Why:** each toast changes the context value, re-rendering every consumer (all
  pages) — unnecessary work during a busy sale.
- **Fix:** split the state list from the stable `push` API (two contexts) or
  `useSyncExternalStore`.
- **Phase:** 3.

**M-10 — Reports totals are computed in the browser**
- **Location:** `Reports.tsx` "Xarajatlar" tab footer (`reduce(...)/100`).
- **Why:** the number is not from `report_service`, ignores `formatMoney`, and will
  drift from the server's `expenses_minor`.
- **Fix:** add `expenses_total_minor` to the report response or show the sum of the
  rendered `Money` values via one formatter.
- **Phase:** 6.

**M-11 — Developer copy leaks into the cashier UI**
- **Location:** `Pos.tsx`/`Products.tsx`/`Inventory.tsx` hints ("Manba: GET
  /api/v1/…"), `Tables.tsx` ("Ma'lumot backend'dan"), `Inventory` stat foot
  ("GET /api/v1/inventory/levels").
- **Why:** non-technical staff see endpoint paths and "backend" wording in the product;
  it signals a prototype.
- **Fix:** replace with user-facing explanations ("Serverdan yangilandi", "Oxirgi
  yangilanish: 12:03"), keep technical detail in `/about`.
- **Phase:** 3.

**M-12 — No audit timeline UI**
- **Location:** `GET /audit` exists (`system.py`); no screen uses it.
- **Why:** the owner cannot see who voided/discounted/paid, although the backend
  stores it — the "immutable history" is invisible.
- **Fix:** an owner "Journal" screen with filters (entity, action, date), pagination,
  and actor names; add it to the sidebar.
- **Phase:** 6.

**M-13 — Version drift**
- **Location:** `desktop/package.json` 0.2.0, `backend/app/config.py` 0.3.0, sidebar
  "CafePOS v0.3.0" (`layout.tsx`), changelog 0.3.0.
- **Why:** support cannot tell which build is installed; `/about` exists but the shell
  does not show it.
- **Fix:** one version source (env/`package.json`) injected at build, reflected in
  `/about` and the sidebar.
- **Phase:** 3/9.

**M-14 — No route-level code splitting**
- **Location:** `App.tsx` imports all 15 pages statically; one 409 kB chunk.
- **Why:** 116.89 kB gzip is acceptable on LAN but the target machine has an HDD and a
  cold start; admin/owner dashboards ship to every user.
- **Fix:** `React.lazy` for admin/settings/report screens, keeping POS routes eager.
- **Phase:** 3.

**M-15 — No stock-aware availability in the POS**
- **Location:** `ProductSelection.tsx` (`available_only` flag only), `TableOrder` add.
- **Why:** a product can be added when its ingredient stock is insufficient; the
  failure appears only at payment (server `NEGATIVE_STOCK`), forcing the cashier to
  rework the order in front of the customer. No low-stock marker on tiles.
- **Fix:** surface stock status/low flag in the product list, warn at add time, and
  disable pay with a clear message (server remains authoritative).
- **Phase:** 5.

**M-16 — Quantity rendering is inconsistent**
- **Location:** `Checkout.tsx` prints `i.qty_milli / 1000` (dot decimal), while
  `TableOrder`/`Inventory` use `formatQty` (comma). Cashier sees "1.5" and "1,5" for
  the same product.
- **Fix:** one `formatQty` for every quantity in the app; add unit tests.
- **Phase:** 3.

**M-17 — Empty-state and error text is inconsistent (and partly technical)**
- **Location:** `Empty` usage across pages mixes titles, error `message` and `code`;
  some pages show both a card error and a toast.
- **Why:** the same failure is explained three ways, and error codes like
  `NEGATIVE_STOCK` reach the cashier untranslated.
- **Fix:** an error-code → Uzbek message map shared with toasts and inline errors.
- **Phase:** 3.

**M-18 — Backups UI lacks real feedback for restore/restart**
- **Location:** `AppSettings.tsx` backups panel; `backups.py:restore` swaps the DB but
  the UI must show "server restarting" and reload.
- **Why:** after a restore the frontend keeps using live connections/cached data; a
  cashier can continue on a stale UI and think the restore failed.
- **Fix:** blocking progress dialog, health polling until the sidecar is ready, then
  forced session refresh.
- **Phase:** 6/9.

### Low

**L-01 — Dead/awkward code in the UI**
- `Tables.tsx` has an `opening` state that is never displayed except in `cursor`;
  `formatMoney`'s `replace` callback has two identical branches
  (`format.ts:10`); `.tnum` exists but only `.num` is used.
- Cleanup during the redesign.

**L-02 — Fragile screenshot script**
- `desktop/scripts/screenshots.mjs` hardcodes seed IDs (`/tables/4`,
  `/products/6/edit`) and depends on the dev server; it breaks on a re-seeded or
  cleaned database (we just cleaned the dev DB).

**L-03 — String dates and lexical comparison**
- `business_date`/`paid_at` are `String` columns compared with `substr`/`<=`; it works
  for ISO but is easy to misuse. Keep, but document a single date format helper.

**L-04 — No root `README.md`**
- There is no run/build/troubleshooting entry point for a new developer.

**L-05 — Unused imports/dead branches**
- e.g. `Reports.tsx` calls `api.reports.products/expenses/cash` guarded by
  `Promise.resolve([])` for inactive tabs; harmless but noisy.

### Test gaps

| Gap | Why it matters | Phase |
|---|---|---|
| No RBAC tests (POS endpoints with/without session, wrong role) | C-01 is invisible today | 4 |
| No idempotency/concurrency tests (double payment, two orders on one table, parallel discount) | C-02/C-04 regressions are silent | 4 |
| No refunds tests (none implemented) | Phase 4 surface incomplete | 4 |
| No frontend unit tests (money/qty formatting, error mapping) | M-16/H-07 class of bugs | 3 |
| No E2E (the required 17-step scenario) | The documented flow is unverified | 8 |
| No lint for the frontend | Inline-style drift and dead code accumulate | 3 |
| No visual regression at 1280/1366/1440/1920 | M-01 is unverified | 3 |

Test count: **64 backend tests** (unit money, API auth/catalog/tables/orders/cash/
inventory-expenses-reports/settings/backups/system, migration integration). Backend
coverage is good for the implemented service layer; it does not exercise authorization,
idempotency, or refunds because those do not exist.

---

## 5. UI/UX redesign direction (Stage 3)

The current UI is not broken, but it is a uniform grid of white cards with the same
padding, the same badge, and the same 13 px muted labels on every screen. That is why it
reads as "generic admin dashboard". The redesign should change hierarchy and rhythm,
not add decoration.

**Visual system**
- **Type**: keep Segoe UI; introduce a display size (32/24) for money and table numbers,
  a 13 px label, and 11 px meta; tighter line-height for numbers. Use one accent
  (warm orange) only for primary action, active nav, and the active table; everything
  else neutral.
- **Surfaces**: one card style per level. Replace repeated bordered cards with
  "surface sections" separated by hairlines; KPI row becomes one panel with dividers
  instead of four identical cards. Drawers/panels use `--surface` with a single shadow.
- **Density**: the POS is a workbench, not a report. Table map on the left, persistent
  order panel on the right (collapsible under 1366), product tiles 3×N with a category
  rail; totals always visible.
- **Motion**: 120 ms opacity/translate only; no bounces; respect
  `prefers-reduced-motion`.
- **Color semantics**: success = free table / paid, accent = occupied, danger =
  payment pending; never reuse accent for both decoration and state.

**Per screen**
1. **Dashboard** — "Bugun" band with gross/net/cash; active orders as a compact list
   with elapsed time; low stock as a warning strip, not a table; shift status pinned.
2. **Tables** — floor-plan style board, zone grouping, status legend, search by
   number/name, keyboard arrows + Enter; card shows elapsed time and total only.
3. **Table order** — two-column workbench, sticky totals, inline quantity editing,
   clear "voided" styling, actions in a bottom action bar.
4. **Product selection** — category rail (left), search + keyboard-first grid,
   low-stock dot, "added ×N" badge on the tile, order panel with running total.
5. **Checkout** — single payment sheet: amount, method segmented control, received
   cash, large change figure, one primary confirm; recent payments visible.
6. **Receipt preview** — thermal-paper look (monospace, 80 mm width, perforation edge),
   print/reprint state, receipt number and cashier.
7. **Products/editor** — master list with category chips and archived filter; editor as
   a side sheet with sectioned form and sticky save bar.
8. **Inventory/stock-in** — valuation band, low-stock first, movement ledger with
   filters; stock-in as a guided form with supplier and line totals.
9. **Expenses** — quick-entry sheet, category chips, today's total, method badges.
10. **Cash shift** — one reconciliation panel: opening, inflows, outflows, expected,
    counted, difference; adjustments in a drawer.
11. **Reports** — period/type segmented control, the profit chain as a single
    waterfall, product table with margin bars.
12. **Settings/Telegram** — grouped form sections, test-connection state, secret
    fields with "replace" affordance.
13. **Login** — keep the PIN pad, add lockout feedback and a clearer brand panel.

**Responsive rules**: 1280 (order panel collapsed, 3 product columns), 1366 (default),
1440/1920 (wider workbench, not larger fonts); internal scrolling only, never page
overflow; min touch/click target 34 px.

---

## 6. Notification system specification (Stage 3)

1. Maximum 3 visible; older ones are removed, not stacked off-screen.
2. Placement top-right (or inline above the action bar on POS), never over the payment
   confirm button.
3. Success auto-dismiss 3 s; error 6 s; critical (shift/close/restore/negative stock)
   persistent until dismissed.
4. Deduplicate identical `kind + text`; increment a counter instead of adding a card.
5. Manual dismiss on every toast; pause timers on hover; progress indicator.
6. Clear timers on unmount and on dismiss; no leaked `setTimeout`.
7. `role="status"` for success, `role="alert"` for errors, one `aria-live` region.
8. Form validation uses inline field errors, not toasts; destructive actions use a
   confirm dialog, not a toast; no `alert()`/`confirm()` anywhere.
9. Split the context so pushing a toast does not re-render every page.

---

## 7. Prioritized plan

Work in five stages, each gated by its own acceptance criteria. Do not start Phase 4
feature work before Stage 2 is green.

### Stage 2 — Correctness & security (blocking)

1. Bind the cafe-owner surface to sessions: add `current_user` to orders, cash,
   catalog, tables, inventory, expenses, reports, telegram, settings, backups;
   propagate the user into audit/movements (`created_by`); scope by `cafe_id` or remove
   multi-cafe (C-01, C-04, H-01).
2. Payment idempotency + server-computed change: `uuid` and `received_minor` in
   `PaymentIn`, unique index, replay returns the stored receipt (C-02, C-03).
3. Discount PIN enforcement; per-section settings validation with an allow-list;
   reject `pin_hash` writes (C-06, H-11).
4. PIN login throttling/lockout + failed-attempt audit (H-08).
5. Global 401 handling, error boundary, connection banner (H-03, H-09).
6. Remove the three fake printing toasts; make the limitation explicit (H-02).
7. Rebuild toasts to the specification above (H-05).
8. Real topbar clock/business date and real Telegram/backend status (H-06).
9. API client: absolute base support, timeout/abort, typed error map (C-05 partial,
   M-04).

**Acceptance:** every POS route returns 401 without a session and 403 for a role
mismatch (tests per router); replaying the same payment UUID returns one payment and
one receipt; change is server-computed and tested for over/under-tender; a wrong
discount PIN is rejected and audited; lockout after N failures; all 64 existing tests
plus new ones green; `ruff` clean; no fake success toasts remain.

### Stage 3 — Design system & screens

1. Tokens v2 (type scale, spacing, radii, elevation, one accent) and CSS remove
   `@media` gap.
2. Primitives: `Page`, `Toolbar`, `DataTable`, `Kpi`, `Section`, `Dock`, `Dialog`,
   `Confirm`, `Toaster`, `EmptyState`, `StatusBadge`; migrate pages off inline styles.
3. Responsive workbench for POS; table board with zones and keyboard navigation.
4. Receipt paper component; sidebar and login refresh.
5. Accessibility: focus trap/restore, labels, `aria-live`, reduced motion.
6. Screenshots at 1280/1366/1440/1920 + overflow/console audit.

**Acceptance:** zero inline layout styles in pages; no horizontal overflow at the four
sizes; dialogs trap focus; toasts meet the spec; screenshots committed; `tsc` and
build clean.

### Stage 4 — Phase 4 completion (Core POS)

1. Implement the missing Phase 4 endpoints: order history, explicit `POST /orders`,
   payments list, refunds (service + routes + audit + tests), receipt preview/print
   queue, optional `close`.
2. Refunds UI, order history, receipt list/reprint, table management, category
   management, payment-method management (or explicitly out of scope in the contract).
3. Keyboard shortcuts and a shortcut help overlay.
4. Stock-aware warnings at add/pay; clear `NEGATIVE_STOCK` messages.
5. Polling/refresh for tables and POS with visibility pause.
6. Tests: RBAC, idempotency, refunds, discounts, concurrent orders, migration.

**Acceptance:** the 17-step E2E scenario passes against the real API and SQLite,
including partial payment, change, table freed, history, cash movements, restart
persistence; refund reduces revenue and restocks only when requested.

### Stage 5 — Phases 5–9

1. Inventory: suppliers, purchases list, valuation, image upload, recipe editor,
   low-stock surfacing, pagination.
2. Finance: daily/weekly/monthly/sales/inventory/profit reports, expense edit,
   audit journal UI.
3. Telegram: real worker/scheduler with outbox retry, manual report, delivery log,
   failure surfacing.
4. QA: Vitest for formatting/error mapping, Playwright E2E, visual checks.
5. Packaging: Tauri 2 shell, sidecar spawn/ready/health/restart, token injection,
   absolute API base, installer and Windows CI, printer integration or an explicit
   deferral.

**Acceptance:** every report number matches the backend ledger; Telegram delivery is
observable and retried; E2E and unit suites green in CI; an installer runs on a clean
Windows 10 i5/8 GB machine, survives a sidecar crash, and keeps data across restarts.

---

## 8. Documentation actions

After approval of this audit:

1. Correct `PROJECT_STATUS.md` (Phase 4–7 actual status, 64 tests) and `TASKS.md`.
2. Record decisions: session-bound POS APIs, payment idempotency, `received_minor`,
   discount PIN, single-cafe vs multi-cafe, printing scope.
3. Amend `API_CONTRACT.md` for path drift (`/bill`, `DELETE /discount`,
   `/inventory/levels`) and mark unimplemented endpoints by phase.
4. Add a root `README.md` (run, test, build, data paths).
5. Keep the 15 screenshots as historical Phase 2 evidence; Stage 3 replaces them.

## 9. Open questions (need an owner decision)

1. **Multi-cafe**: is the admin "create cafe/owner" feature real, or should the MVP be
   a single-cafe install? This decides the schema change (C-04).
2. **Printing**: which printer and connection (USB/network), and does Phase 4 need
   printing, or is the button hidden until Phase 9?
3. **Refunds**: restock by default? Which revenue/COGS treatment for a partial refund?
4. **Receipt numbering**: must a failed print consume a number, or is the number
   allocated at payment (current behavior)?
5. **Telegram**: who runs the bot worker in an offline-first product — the sidecar
   process itself, or only when online?
6. **Windows build**: which CI produces the installer (the target machine cannot
   cross-compile)?
