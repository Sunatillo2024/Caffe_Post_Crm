# CafePOS — Database Schema

**Phase:** 1 — Architecture
**Date:** 2026-12-01 · **Tenancy update:** 2026-12-03 (`f1a2b3c4d5e6`)

Engine: SQLite (WAL, foreign keys ON). All money columns are **integer minor units (tyiyn)**.
All quantity columns are **integer milli-units (×1000)**. All timestamps are local
ISO-8601 strings (`Asia/Bishkek`, +06:00). IDs: integer PKs for reference entities;
UUIDs additionally on orders/payments/refunds for idempotency.

## 0. Multi-cafe isolation (mandatory rule)

Every business table (products, categories, recipes, tables, orders, order
items, payments, refunds, refund items, cash shifts, cash movements, expenses,
expense categories, stock levels, stock movements, suppliers, purchases,
purchase items, payment methods, telegram outbox) has
**`cafe_id INTEGER NOT NULL REFERENCES cafes(id)`** and an index on it.
`audit_log.cafe_id` is nullable because platform-admin actions belong to no
cafe. Uniqueness that used to be global is now scoped to the cafe:

| Table | Constraint |
|---|---|
| `tables` | `UQ (cafe_id, number)` — two cafes may both have table №1 |
| `product_categories` | `UQ (cafe_id, name)` |
| `payment_methods` | `UQ (cafe_id, name)` |
| `expense_categories` | `UQ (cafe_id, name)` |
| `suppliers` | `UQ (cafe_id, name)` |
| `cash_shifts` | partial unique `(cafe_id)` where `status='open'` |
| `app_settings` | PK `(cafe_id, key)` |
| `counters` | PK `(cafe_id, name)` — receipts restart per cafe |

The owner's `cafe_id` comes only from the authenticated session account and is
bound to the SQLAlchemy session by `require_cafe_owner`; no endpoint accepts a
cafe id from the client. Cross-cafe ids return 404.

Migration `f1a2b3c4d5e6` added the columns, backfilled every pre-tenant row to
the newest cafe (the operator-approved “demo” cafe on the live DB; cafe №1 on a
fresh install), rebuilt the affected tables and verified referential integrity.
`g2b3c4d5e6f7` then added the nullable audit/telegram foreign keys and the
composite shift index, so `alembic check` is clean. The migration set does not
delete or merge records; `downgrade()` cannot merge per-cafe
duplicates and should be replaced by restoring the automatic pre-migration
backup when such a conflict exists.

---

## 1. ER Diagram

```mermaid
erDiagram
    TABLES ||--o{ ORDERS : hosts
    ORDERS ||--|{ ORDER_ITEMS : contains
    PRODUCTS ||--o{ ORDER_ITEMS : sold_as
    PRODUCT_CATEGORIES ||--o{ PRODUCTS : groups
    PRODUCTS ||--o{ RECIPE_ITEMS : "recipe product"
    PRODUCTS ||--o{ RECIPE_ITEMS : "ingredient"
    ORDERS ||--|{ PAYMENTS : paid_by
    PAYMENT_METHODS ||--o{ PAYMENTS : method
    ORDERS ||--o{ REFUNDS : refunded
    REFUNDS ||--|{ REFUND_ITEMS : details
    ORDER_ITEMS ||--o{ REFUND_ITEMS : returns
    CASH_SHIFTS ||--o{ ORDERS : business_date
    CASH_SHIFTS ||--o{ PAYMENTS : shift
    CASH_SHIFTS ||--o{ CASH_MOVEMENTS : ledger
    CASH_SHIFTS ||--o{ EXPENSES : shift
    EXPENSE_CATEGORIES ||--o{ EXPENSES : category
    PRODUCTS ||--o{ STOCK_LEVELS : balance
    PRODUCTS ||--o{ STOCK_MOVEMENTS : moves
    STOCK_MOVEMENTS }o--o| ORDER_ITEMS : "sale/consumption link"
    STOCK_MOVEMENTS }o--o| SUPPLIER_PURCHASES : "purchase link"
    SUPPLIERS ||--o{ SUPPLIER_PURCHASES : supplies
    SUPPLIER_PURCHASES ||--|{ SUPPLIER_PURCHASE_ITEMS : lines
    SUPPLIER_PURCHASE_ITEMS }o--|| PRODUCTS : item
    TELEGRAM_OUTBOX ||--o{ TELEGRAM_DELIVERY_LOG : attempts
```

## 2. Table Definitions

Legend: `PK` primary key · `FK` foreign key · `UQ` unique · `IDX` indexed · `*` integer minor units · `†` integer milli-units.

### 2.1 Catalog

**product_categories**
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| cafe_id | INTEGER | FK cafes, NOT NULL, IDX |
| name | TEXT | NOT NULL, UQ with cafe_id |
| sort | INTEGER | default 0 |
| is_archived | INTEGER | default 0 |

**products**
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| name | TEXT | NOT NULL |
| category_id | INTEGER | FK product_categories, NULL allowed |
| unit | TEXT | 'pcs','kg','l','portion' — default 'pcs' |
| is_weighted | INTEGER | 0/1 — enables decimal entry at POS |
| selling_price_minor | INTEGER * | NOT NULL ≥ 0 |
| cost_price_minor | INTEGER * | fallback cost for `stock_mode='simple'` without WAC history |
| stock_mode | TEXT | 'none' \| 'simple' \| 'recipe' |
| min_stock_milli | INTEGER † | low-stock threshold (NULL = none) |
| is_available | INTEGER | 0/1 (hide from POS) |
| image_path | TEXT | nullable |
| is_archived | INTEGER | soft delete (history-safe) |
| created_at / updated_at | TEXT | ISO-8601 |

**recipe_items** — recipe for `stock_mode='recipe'` products
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| product_id | INTEGER | FK products (the recipe product), UQ with ingredient_id |
| ingredient_id | INTEGER | FK products (must be `stock_mode='simple'`) |
| qty_milli | INTEGER † | ingredient amount per 1 unit of product |
| note | TEXT | |

### 2.2 Tables & Orders

**tables**
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| cafe_id | INTEGER | FK cafes, NOT NULL, IDX |
| number | INTEGER | NOT NULL, UQ with cafe_id |
| capacity | INTEGER | NOT NULL, default 4 (1–100) |
| name | TEXT | display label |
| is_active | INTEGER | 0/1 |
| sort | INTEGER | |

Table status is **derived**, never stored: available / occupied / payment_pending
(computed from the table's active order — see BUSINESS_RULES §2).

**orders**
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| uuid | TEXT | UQ, client-generated idempotency key |
| table_id | INTEGER | FK tables (NULL = takeaway, reserved for future) |
| status | TEXT | 'open' \| 'awaiting_payment' \| 'paid' \| 'cancelled' |
| shift_id | INTEGER | FK cash_shifts (business date of the order) |
| opened_at / closed_at | TEXT | ISO-8601 |
| subtotal_minor | INTEGER * | Σ active line totals (snapshot) |
| discount_minor | INTEGER * | applied discount (snapshot) |
| total_minor | INTEGER * | subtotal − discount (snapshot) |
| outstanding_minor | INTEGER * | total − (Σ payments − Σ refunds) |
| cancel_reason | TEXT | required when cancelled |
| note | TEXT | order-level note |
| created_at | TEXT | |

IDX: (table_id, status), (status), (shift_id, status). Partial unique index: one active
order per table: `UNIQUE(table_id) WHERE status IN ('open','awaiting_payment')`.

**order_items**
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| order_id | INTEGER | FK orders, NOT NULL |
| product_id | INTEGER | FK products (set NULL only if product row physically deleted — never happens in practice: soft delete) |
| name_snapshot | TEXT | product name at sale time (immutable history) |
| unit_price_minor | INTEGER * | selling price snapshot |
| qty_milli | INTEGER † | ordered quantity |
| line_total_minor | INTEGER * | snapshot, HALF_UP |
| unit_cost_minor | INTEGER * | COGS snapshot at close time (WAC or recipe cost) |
| cost_source | TEXT | 'wac' \| 'recipe' \| 'manual' |
| status | TEXT | 'active' \| 'voided' |
| void_reason | TEXT | required when voided |
| note | TEXT | per-item note |
| created_at | TEXT | |

### 2.3 Payments & Refunds

**payment_methods** (seeded: Cash, Card terminal, + configurable)
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| name | TEXT | UQ |
| kind | TEXT | 'cash' \| 'non_cash' |
| is_enabled | INTEGER | 0/1 |
| sort | INTEGER | |

**payments** — immutable; corrections are refunds, never edits/deletes
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| uuid | TEXT | UQ, idempotency key |
| order_id | INTEGER | FK orders |
| method_id | INTEGER | FK payment_methods |
| amount_minor | INTEGER * | paid amount (> 0) |
| change_minor | INTEGER * | change given back (cash only, ≥ 0) |
| receipt_number | INTEGER | sequential per business date (counters table) |
| shift_id | INTEGER | FK cash_shifts |
| business_date | TEXT | 'YYYY-MM-DD' (denormalized for reports) |
| created_at | TEXT | |
| created_by | TEXT | cashier username (added `d4e9f6a2b031`) |

IDX: (business_date), (order_id), (shift_id).

**refunds** — reversal records referencing payments
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| uuid | TEXT | UQ, idempotency key |
| order_id | INTEGER | FK orders |
| payment_id | INTEGER | FK payments (reversed tendering method) |
| shift_id | INTEGER | FK cash_shifts (open when refunded) |
| reason | TEXT | required |
| total_minor | INTEGER * | refunded amount |
| restock | INTEGER | 0/1 — return selected lines to stock |
| receipt_number | INTEGER | refund slip number (shared receipt series, D-039) |
| business_date | TEXT | 'YYYY-MM-DD' |
| created_by | TEXT | cashier username |
| created_at | TEXT | |

IDX: (order_id), (business_date). Added by migration `d4e9f6a2b031`.

**refund_items**
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| refund_id | INTEGER | FK refunds |
| order_item_id | INTEGER | FK order_items |
| qty_milli | INTEGER † | quantity returned |
| amount_minor | INTEGER * | refunded amount for this line |

### 2.4 Stock & Purchases

**stock_levels** — current balance per product (transactionally maintained)
| Column | Type | Constraints |
|---|---|---|
| product_id | INTEGER | PK, FK products |
| qty_milli | INTEGER † | on hand |
| avg_cost_minor | INTEGER * | weighted average cost **per base unit** |
| updated_at | TEXT | |

**stock_movements** — immutable ledger (no deletes; corrections are opposite movements)
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| product_id | INTEGER | FK products |
| type | TEXT | 'opening' \| 'purchase' \| 'sale' \| 'consumption' \| 'sale_return' \| 'adjustment_in' \| 'adjustment_out' \| 'waste' |
| qty_delta_milli | INTEGER † | signed |
| unit_cost_minor | INTEGER * | cost snapshot at movement time |
| order_id | INTEGER | FK orders, nullable |
| order_item_id | INTEGER | FK order_items, nullable |
| purchase_id | INTEGER | FK supplier_purchases, nullable |
| reason | TEXT | required for adjustments/waste |
| created_at | TEXT | |
| created_by | TEXT | actor |

IDX: (product_id, created_at), (type, created_at).

**suppliers**
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| name | TEXT | UQ |
| phone / note | TEXT | |
| is_archived | INTEGER | 0/1 |

**supplier_purchases**
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| supplier_id | INTEGER | FK suppliers |
| purchased_at | TEXT | |
| total_minor | INTEGER * | Σ lines |
| note | TEXT | |
| created_at | TEXT | |

**supplier_purchase_items**
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| purchase_id | INTEGER | FK supplier_purchases |
| product_id | INTEGER | FK products |
| qty_milli | INTEGER † | |
| unit_cost_minor | INTEGER * | |

### 2.5 Cash Register

**cash_shifts**
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| business_date | TEXT | 'YYYY-MM-DD' — all shift transactions carry this date |
| status | TEXT | 'open' \| 'closed' |
| opened_at / closed_at | TEXT | |
| opening_balance_minor | INTEGER * | counted cash at open |
| counted_closing_minor | INTEGER * | counted cash at close (nullable until closed) |
| expected_closing_minor | INTEGER * | opening + Σ cash movements |
| difference_minor | INTEGER * | counted − expected (surplus/deficit) |
| note | TEXT | |

Partial unique index: one open shift at a time.

**cash_movements** — the cash ledger (immutable)
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| shift_id | INTEGER | FK cash_shifts |
| type | TEXT | 'opening' \| 'payment' \| 'refund' \| 'change_given' \| 'expense' \| 'adjustment_in' \| 'adjustment_out' |
| amount_minor | INTEGER * | signed (in + / out −) |
| payment_id / refund_id / expense_id | INTEGER | FKs, nullable, one set per row |
| reason | TEXT | required for adjustments |
| created_at / created_by | TEXT | |

### 2.6 Expenses

**expense_categories**
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| name | TEXT | UQ |
| sort | INTEGER | |
| is_archived | INTEGER | 0/1 |

**expenses**
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| uuid | TEXT | UQ |
| category_id | INTEGER | FK expense_categories |
| amount_minor | INTEGER * | > 0 |
| paid_at | TEXT | |
| description | TEXT | |
| method | TEXT | 'cash' \| 'card' \| 'other' (non-cash methods don't move the register) |
| shift_id | INTEGER | FK cash_shifts, NULL for non-cash |
| created_at | TEXT | |

### 2.7 System

**app_settings** — key/value store, JSON values (typed Pydantic objects in code)
| Column | Type | Constraints |
|---|---|---|
| cafe_id | INTEGER | PK part; `0` = platform state (`security`) |
| key | TEXT | PK part |
| value_json | TEXT | |

Keys: `cafe`, `currency`, `language`, `printer`, `receipt`, `telegram`, `backup`,
`pos` (discount PIN hash, negative-stock policy, etc.).

**counters** — transactional sequence numbers (receipt numbers per business date)
| Column | Type | Constraints |
|---|---|---|
| cafe_id | INTEGER | PK part (not a FK: `0` is platform state) |
| name | TEXT | PK part (`receipt`) |
| value | INTEGER | |

**audit_log**
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| created_at | TEXT | |
| actor | TEXT | 'cashier' \| 'backend' \| 'telegram' \| 'system' |
| action | TEXT | e.g. 'payment.created', 'product.updated', 'settings.telegram.changed' |
| entity_type / entity_id | TEXT | |
| payload_json | TEXT | snapshot/diff |

### 2.8 Telegram Outbox

**telegram_outbox**
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| uuid | TEXT | UQ — dedup key |
| channel | TEXT | 'daily_report' \| 'manual_report' \| 'test' |
| payload_json | TEXT | full message |
| status | TEXT | 'pending' \| 'sending' \| 'sent' \| 'failed' |
| attempts | INTEGER | |
| next_attempt_at | TEXT | backoff |
| last_error | TEXT | |
| created_at / sent_at | TEXT | |

**telegram_delivery_log**
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK |
| outbox_id | INTEGER | FK telegram_outbox |
| attempted_at | TEXT | |
| ok | INTEGER | 0/1 |
| http_status | INTEGER | nullable |
| error | TEXT | |

## 3. Schema Notes

1. **No destructive deletes** in financial domains: products/categories/suppliers use
   `is_archived`; orders/payments/movements are immutable; corrections are reversal records.
2. **Derived values** (`orders.total_minor`, `stock_levels.qty_milli`) are transactionally
   recomputed on every write; a reconciliation job (startup + nightly) re-verifies them
   against their ledgers and logs mismatches.
3. **Seed data** (initial Alembic migration): 10 tables, default categories (Drinks, Food,
   Desserts, Other), payment methods (Cash, Card), expense categories (Rent, Salaries,
   Supplies, Utilities, Other), default settings skeleton.
4. All string enum values are validated in Pydantic schemas; CHECK constraints added where SQLite supports them.
