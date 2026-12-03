# CafePOS — API Contract

**Phase:** 1 — Architecture
**Date:** 2026-12-01 · **Tenancy update:** 2026-12-03

Local, loopback-only REST API served by the FastAPI sidecar. The frontend is the only
client (plus the Tauri shell for health/shutdown). The authoritative machine-readable
contract will be the OpenAPI schema generated at `/openapi.json` (Phase 3); this document
defines the contract surface and conventions now.

---

## 1. Conventions

| Topic | Rule |
|---|---|
| Base URL | `http://127.0.0.1:{port}/api/v1` |
| Auth | Header `X-CafePOS-Token: {launch-token}` on every request. 401 otherwise. Token injected by Tauri per launch. **Business, finance and settings routes additionally require `Authorization: Bearer <session>` from `POST /auth/login` (role `cafe_owner`); the launch token alone is not a cashier login.** `/health`, `/about`, `/shutdown` and `/auth/*` use only the launch token. `/admin/*` and `/backups/*` require role `admin` |
| Tenant scope | Owner routes use the `cafe_id` of the session account only. A cafe id supplied by the client is ignored, and a record owned by another cafe responds `404 NOT_FOUND` (never `403`). Admin routes aggregate explicitly with per-cafe breakdowns |
| Content-Type | `application/json`; UTF-8 |
| Money | **integer minor units (tyiyn)** in every request/response field suffixed `_minor` |
| Quantities | **integer milli-units (×1000)** in fields suffixed `_milli` |
| Dates | `YYYY-MM-DD` (business dates) |
| Timestamps | ISO-8601 local with offset, e.g. `2026-12-01T09:15:00+06:00` |
| Enums | lowercase strings exactly as listed in DATABASE_SCHEMA.md |
| Pagination | `?limit=50&offset=0` → `{ items: [], total: number }` |
| Idempotency | `POST /orders/{id}/payments` requires a client UUID (`uuid`, ≤36 chars). Replay with the same UUID returns the stored result with `201`; the same UUID with a different order/method/amount returns 409 `IDEMPOTENCY_CONFLICT`. A unique index on `payments.uuid` is the database backstop. Refunds are idempotent by the same mechanism (`refunds.uuid`). `POST /orders`, expenses and purchases are not idempotent yet |
| Errors | HTTP status + body `{ "detail": "human message", "code": "MACHINE_CODE", "field_errors": [{ "field": "...", "message": "..." }] }` |
| Codes | e.g. `NO_OPEN_SHIFT`, `OUTSTANDING_EXCEEDED`, `NEGATIVE_STOCK`, `ORDER_NOT_PAYABLE`, `IDEMPOTENCY_CONFLICT`, `BACKUP_INVALID`, `DISCOUNT_PIN_REQUIRED`, `INVALID_DISCOUNT_PIN`, `TOO_MANY_ATTEMPTS` |
| Change | The server computes `change_minor` from `received_minor` for cash; it never accepts a client-computed change value |
| Login throttle | After `CAFEPOS_LOGIN_MAX_ATTEMPTS` consecutive wrong PINs (default 5) logins are locked for `CAFEPOS_LOGIN_LOCKOUT_SECONDS` (default 60) and return 429 `TOO_MANY_ATTEMPTS`. A successful login resets the counter |
| Settings | `PUT /settings/{section}` accepts only the allow-listed keys/types for that section; unknown keys (including `pin_hash`) return 422 `VALIDATION_ERROR` with `field_errors` |
| Concurrency | `If-Match: {version}` optional optimistic-lock header on order/table mutations; 409 on conflict |

## 2. Endpoints

### 2.1 System
| Method | Path | Purpose | Key request → response |
|---|---|---|---|
| GET | `/health` | Liveness (shell handshake; token still required) | → `{ status, version, schema_version, data_dir, time }` |
| POST | `/shutdown` | Graceful shutdown (shell) | → `{ ok: true }` |
| GET | `/bootstrap` | Single call for initial UI state | → tables, categories, payment methods, current shift, today's summary, settings (safe subset), app version |
| GET | `/audit` | Audit trail (paginated, filterable) | `?entity_type=&action=&from=&to=` → items |

### 2.2 Tables
| Method | Path | Purpose |
|---|---|---|
| GET | `/tables` | Cafe's tables + derived status + active order summary. Query: `q` (number/name), `status` (`available`/`occupied`/`payment_pending`/`inactive`) |
| POST | `/tables` | Create a table (`number` 1–9999, optional `name`, `capacity` 1–100). Duplicate number **within the cafe** → 409 `DUPLICATE_TABLE` |
| GET | `/tables/{id}` | Table detail + active order id |
| GET | `/tables/{id}/orders` | Closed order history for the table (paginated) |
| PUT | `/tables/{id}` | Update number/name/capacity/active/sort; duplicate number → 409 |
| DELETE | `/tables/{id}` | Deactivate a table. A table with an active order → 409 `TABLE_HAS_ACTIVE_ORDER`; history is never deleted |

### 2.3 Orders
| Method | Path | Purpose | Key body fields |
|---|---|---|---|
| POST | `/orders` | Open order for a table (idempotent) | `uuid, table_id, note?` |
| GET | `/orders/{id}` | Full order: items (incl. voided), totals, payments, refunds, status |
| GET | `/orders?status=open\|awaiting_payment&table_id=` | Lists (POS/table screens) |
| POST | `/orders/{id}/items` | Add items (batch allowed) | `items: [{ product_id, qty_milli, note? }]` |
| PATCH | `/orders/{id}/items/{item_id}` | Change qty/note of an active item | `qty_milli?, note?` |
| POST | `/orders/{id}/items/{item_id}/void` | Void line (pre-payment) | `reason` |
| POST | `/orders/{id}/discount` | Apply order discount (PIN required when `settings.pos.discount_pin_enabled` has a PIN) | `{ amount_minor, reason, pin? }` → 403 `DISCOUNT_PIN_REQUIRED` / `INVALID_DISCOUNT_PIN` |
| POST | `/orders/{id}/discount/remove` | Remove discount (audited) | `reason` |
| POST | `/orders/{id}/request-bill` | status → `awaiting_payment` (table = payment pending) | — |
| POST | `/orders/{id}/resume` | Back to `open` (add more items) | — |
| POST | `/orders/{id}/cancel` | Cancel order (must be unpaid) | `reason` |
| POST | `/orders/{id}/close` | **Finalize: runs stock consumption + receipt generation atomically** | — |

Ordering of statuses is enforced server-side (BUSINESS_RULES §2).

### 2.4 Payments & Refunds
| Method | Path | Purpose | Key body fields |
|---|---|---|---|
| POST | `/orders/{id}/payments` | Payment (full or partial; idempotent by `uuid`) | `{ uuid, method_id, amount_minor, received_minor? }` → payment + **server-computed** change + new outstanding. Cash requires `received_minor ≥ amount_minor`; non-cash rejects `received_minor ≠ amount_minor` (422) |
| GET | `/orders/{id}/payments` | Payment history | items |
| POST | `/orders/{id}/refunds` | Refund (idempotent, audited, restock option) | `{ uuid, reason, amount_minor?, payment_id?, items?: [{ order_item_id, qty_milli }], restock? }` → `RefundOut`; 409 `REFUND_EXCEEDED`, 409 `NO_OPEN_SHIFT` |
| GET | `/orders/{id}/refunds` | Refund history for an order | — |
| GET | `/orders/{id}/payments` | Payments of one order (incl. `refunded_minor`) | — |
| GET | `/payments?from=&to=&method_id=&q=&limit=` | Payment history (receipt, order, table, method, cashier, refunded amount) | — |
| GET | `/receipts/latest`, `/receipts/{n}` | Receipt payload for preview/reprint | — |

Payment rules: `amount_minor ≤ outstanding_minor`; overpayment is expressed as
`received_minor` (cash tendered) with computed `change_minor`; refunds cannot exceed
`Σ payments − Σ refunds`. All server-enforced (BUSINESS_RULES §3–4).

### 2.5 Catalog & Recipes
| Method | Path | Purpose |
|---|---|---|
| GET/POST | `/categories` | List / create (archivable) |
| PATCH | `/categories/{id}` | Rename / archive / reorder |
| GET/POST | `/products` | List (filter: category, availability, stock mode, search, low-stock) / create |
| GET/PATCH | `/products/{id}` | Detail / update (archive instead of delete) |
| GET/PUT | `/products/{id}/recipe` | Get recipe / replace recipe items `[{ ingredient_id, qty_milli }]` |
| POST | `/products/{id}/image` | Upload/replace photo (multipart `file`; JPG/PNG/WEBP by magic bytes; ≤5 MB) |
| DELETE | `/products/{id}/image` | Remove photo and delete the stored file |
| GET | `/media/products/{file}` | Read-only static image (no session; loopback sidecar) |

### 2.6 Inventory
| Method | Path | Purpose | Key body fields |
|---|---|---|---|
| GET | `/inventory` | Current levels: product, qty, avg cost, valuation, min_stock, low-stock flag | — |
| GET | `/inventory/movements` | Ledger (filter: product, type, date range) | — |
| POST | `/inventory/adjustments` | Manual adjustment / waste | `product_id, type, qty_delta_milli, unit_cost_minor?, reason` |
| GET/POST | `/suppliers` | List / create supplier | `name, phone?, note?` |
| GET/POST | `/purchases` | Purchase list / create (atomic: items + movements + WAC update) | `supplier_id, purchased_at, items: [{ product_id, qty_milli, unit_cost_minor }], note?` |
| GET | `/inventory/valuation` | Σ qty × avg_cost by product/category | — |

### 2.7 Expenses
| Method | Path | Purpose | Key body fields |
|---|---|---|---|
| GET/POST | `/expense-categories` | List / create | `name` |
| GET/POST | `/expenses` | List (filter: date, category, method) / create (idempotent; cash → linked cash movement) | `uuid, category_id, amount_minor, paid_at, description?, method` |
| PATCH | `/expenses/{id}` | Edit only unpaid-for-cash day corrections are reversals? **No** — expenses are editable pre-shift-close of their business date; after that: reversal + new record (BUSINESS_RULES §6) | — |

### 2.8 Cash Register
| Method | Path | Purpose | Key body fields |
|---|---|---|---|
| GET | `/cash-shifts/current` | Open shift or null | — |
| POST | `/cash-shifts/open` | Open shift (one at a time) | `opening_balance_minor` |
| POST | `/cash-shifts/close` | Close: computes expected, records counted + difference | `counted_closing_minor, note?` |
| GET | `/cash-shifts?from=&to=` | Shift history | — |
| GET | `/cash-shifts/{id}` | Shift detail: ledger movements, payments, expenses | — |
| GET | `/cash-register` | Live register view: opening, current expected balance, movement list | — |
| POST | `/cash-register/adjustments` | In/out correction with reason | `type, amount_minor, reason` |

### 2.9 Reports
| Method | Path | Purpose |
|---|---|---|
| GET | `/reports/daily?date=` | Dashboard + daily report numbers |
| GET | `/reports/weekly?date=` | ISO week (Monday start) |
| GET | `/reports/monthly?month=` | Calendar month (`YYYY-MM`) |
| GET | `/reports/sales?from=&to=&group_by=product\|category\|hour` | Sales breakdown |
| GET | `/reports/products?from=&to=` | Product performance (qty, revenue, COGS, profit) |
| GET | `/reports/inventory?from=&to=` | Stock received/issued per product for the period, plus balance and value |
| GET | `/reports/cash?date=` | Shift reconciliation numbers |
| GET | `/reports/profit?from=&to=` | Gross profit → operating result chain |

All report figures are computed server-side from ledgers (BUSINESS_RULES §7 formulas);
the frontend only renders.

### 2.10 Telegram
| Method | Path | Purpose |
|---|---|---|
| GET/PUT | `/settings/telegram` | Get / save config (token write-only; never returned) |
| POST | `/telegram/test` | Send test message to owner chat (outbox) |
| POST | `/telegram/report-now` | Enqueue manual daily report |
| GET | `/telegram/outbox` | Queue status (paginated) |
| GET | `/telegram/delivery-log` | Delivery attempts (paginated) |

### 2.11 Admin cafés
| Method | Path | Purpose |
|---|---|---|
| GET | `/admin/stats` | Platform totals across cafes (admin view only) |
| GET | `/admin/cafes` | Every cafe with its owner |
| GET | `/admin/cafes/stats` | **Per-cafe** orders, paid orders, revenue, refunds, products and tables — never merged into another cafe |
| POST | `/admin/cafes` | Create a cafe + owner; seeds its own settings, payment methods and expense categories |
| PATCH | `/admin/cafes/{id}` | Rename/address/activate/assign owner |
| GET | `/admin/users`, POST `/admin/owners`, PATCH `/admin/users/{id}` | Owner accounts and cafe binding |

### 2.12 Settings, Backups, Printer
| Method | Path | Purpose |
|---|---|---|
| GET/PUT | `/settings/{section}` | Cafe-scoped: `cafe` \| `currency` \| `language` \| `printer` \| `receipt` \| `backup` \| `pos`. PUT is an allow-list merge: unknown keys and `pin_hash` are rejected (422). Currency is fixed to `KGS`; no conversion is performed |
| GET | `/print/printers` | Installed Windows spooler queues (or POSIX CUPS queues in development), default and saved selection; read-only |
| POST | `/print/receipts/{receipt_number}` | Render + enqueue a receipt on the configured printer |
| POST | `/print/refunds/{refund_id}` | Render + enqueue a refund slip |
| POST | `/print/test` | Test slip (validates queue + 58/80 mm width) |
| GET | `/print/jobs?limit=` | Durable spool jobs with status (`printed`/`pending`/`rendered`/`failed`) |
| POST | `/print/jobs/{id}/retry` | Re-send a stored job |
| `printer` settings keys | `enabled`, `auto_print`, `queue_name`, `width_mm` (58/80), `copies` (1–5) | Validated allow-list; auto-print runs only after a newly created payment |
| GET | `/backups` | **Admin only.** List + manifest info. A database snapshot contains every cafe, so owners cannot list, create or restore one |
| POST | `/backups` | **Admin only.** Create backup now |
| POST | `/backups/{name}/restore` | **Admin only.** Validate → restore → restart (returns `{ ok }`; shell restarts sidecar) |
| GET | `/about` | Versions, schema version, data dir, log path (for support) |

## 3. Non-Functional Contract

- **Performance:** p95 < 150 ms for all reads on the target hardware; report queries < 1 s for a year of data.
- **Atomicity:** payment/close/refund/purchase endpoints are single transactions — either all effects (order state, cash movement, stock movements, counters) apply or none.
- **Validation:** all financial invariants enforced server-side (outstanding, negative stock policy, shift open, discount PIN); the UI mirrors messages from `field_errors`.
- **Idempotency:** unique `uuid` columns return the stored entity on replay — duplicate payments are impossible.
- **Observability:** every mutation writes `audit_log`; every outbox send writes `telegram_delivery_log`.
