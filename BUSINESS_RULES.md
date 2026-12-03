# CafePOS — Business Rules & Financial Formulas

**Phase:** 1 — Architecture
**Date:** 2026-12-01

This document is normative. Every rule listed here must be enforced **server-side**
(services layer) and covered by a test. The UI never computes money.

---

## 1. Money & Quantity Rules

- **M1.** All monetary values are integer minor units: **1 KGS = 100 tyiyn**.
- **M2.** All quantities are integer milli-units: **1 unit = 1000 milli** (grams for kg).
- **M3.** Division/percentages/WAC calculations use `Decimal`; final values are rounded
  **HALF_UP** and stored as integers. Rounding happens once per stored value
  (per line total, per discount total, per WAC update) — never cumulatively re-rounded.
- **M4.** Float is forbidden in any financial path (lint-enforced).
- **M5.** Unit prices are per base unit (per piece, per kg, per liter). A line total is:

  ```
  line_total_minor = round_half_up(unit_price_minor × qty_milli / 1000)
  ```

- **M6.** Selling prices ≥ 0. Discounts cannot make an order total negative (clamped at 0).

## 2. Tables & Order State Machine

**Table states (derived, never stored):**

| Order status of table's active order | Table state |
|---|---|
| none (no active order) | Available |
| `open` | Occupied |
| `awaiting_payment` | Payment pending |
| (`paid` / `cancelled` — order closed) | Available |

**Order state machine (transitions only via these operations):**

```
open ──request-bill──▶ awaiting_payment ──full payment──▶ paid
 │                        │  ▲
 │                        └─resume──▶ open            (add more items)
 ├──cancel (reason, unpaid only)──▶ cancelled
 └──(items can be added/edited/voided while open or awaiting_payment)
```

Rules:
- **O1.** One active order per table (DB-enforced partial unique index).
- **O2.** Opening an order requires an open cash shift (business date = shift date).
- **O3.** Items can be added/edited while `open` or `awaiting_payment`. Voiding an item
  requires a reason; voids are kept as `voided` lines (audit), never deleted.
- **O4.** Stock availability is a **soft warning** at add time (shows current level);
  the **hard check** happens at close (rule S3).
- **O5.** Cancellation requires: no payments on the order, a reason. Cancelled orders
  remain in history.
- **O6.** All totals are snapshots recomputed transactionally on every item change:
  `subtotal` → `discount` → `total` → `outstanding`.

## 3. Payment Rules

- **P1.** Payment requires an open shift. `amount_minor > 0` and
  `amount_minor ≤ outstanding_minor`. Attempting more → 422 `OUTSTANDING_EXCEEDED`.
- **P2.** Cash overpayment is expressed as tendered vs change:
  `received_minor ≥ amount_minor` (cash only) → `change_minor = received − amount`,
  recorded as `change_given` cash movement. Card/other: change always 0.
- **P3.** Partial payments are allowed; order stays `awaiting_payment` until
  `outstanding_minor == 0`, then automatically transitions to `paid` and the table
  becomes available.
- **P4.** Every payment is idempotent by client `uuid`. Duplicate submission returns the
  original payment; the cash register is **never** double-counted.
- **P5.** Each payment creates exactly one `cash_movement('payment', +amount)` for cash
  methods; non-cash payments do not move the register (they move only the order's
  outstanding and count in revenue).
- **P6.** Payments are immutable. Corrections = refunds (§4), never edits/deletes.

## 4. Refund Rules

- **R1.** Refund total cannot exceed `Σ payments − Σ refunds` for the order.
- **R2.** Refund is either item-based (`refund_items`: choose lines + qty) or amount-based;
  both require a reason. Refunds are audited (`audit_log`).
- **R3.** A cash-method refund creates `cash_movement('refund', −amount)`; non-cash refund
  reverses the payment's method but does not move the register.
- **R4.** Restock option: returns stock only for `stock_mode='simple'` items via
  `sale_return` movements at the original sale cost snapshot. Recipe products do **not**
  return ingredients (consumed goods are non-returnable in practice; documented policy).
- **R5.** Refunds do not reopen the order; the order stays `paid`. Refunded orders remain
  in sales history with their net figure.

## 5. Discount Rules

- **D1.** Discounts are order-level: `percent` or `fixed`:
  `discount_minor = round_half_up(subtotal × pct / 100)` or the fixed amount (clamped to subtotal).
- **D2.** Applying/removing a discount requires the admin PIN when the `pos.discount_pin_enabled`
  setting is on (default: on). Reason is mandatory; both actions are audited.
- **D3.** Discounts are recorded as a snapshot on the order; revenue reports show
  gross sales and discounts separately (never conflated).

## 6. Expenses

- **E1.** Expense requires category, amount > 0, paid_at, method.
- **E2.** Cash expenses create `cash_movement('expense', −amount)`; card/other expenses do
  not touch the register.
- **E3.** **Inventory purchases are NOT expenses.** They convert cash to inventory value
  (asset) — they appear in inventory valuation and COGS, never in operating expenses.
  Double counting is prevented by construction (different ledgers).
- **E4.** An expense may be edited while its business date's shift is still open (or no
  shift exists for that date). After the shift is closed: editing is forbidden; a
  correction is a **reversal expense** (new record `reversed_of`) + re-entry. No deletions.

## 7. Financial Formulas (normative)

Definitions for a business date `D` (all money in tyiyn, computed server-side from ledgers):

```
GrossSales(D)        = Σ payments.amount_minor          where business_date = D
Refunds(D)           = Σ refunds.total_minor             where business_date = D
Discounts(D)         = Σ orders.discount_minor           where shift.business_date = D and status = 'paid'
NetSales(D)          = GrossSales(D) − Refunds(D)
                       (discounts are shown as a line, not subtracted twice)

COGS(D)              = Σ |qty_delta_milli / 1000 × unit_cost_minor|
                       over stock_movements where type ∈ {sale, consumption} and
                       shift.business_date = D   (round per movement, HALF_UP)

GrossProfit(D)       = NetSales(D) − COGS(D)

OperatingExpenses(D) = Σ expenses.amount_minor where paid_at date = D
                       (cash + non-cash; inventory purchases excluded by E3)

NetOperatingResult(D)= GrossProfit(D) − OperatingExpenses(D)

CashBalance(shift)   = opening_balance_minor + Σ cash_movements.amount_minor (all types)
ExpectedClosing      = CashBalance(shift) at close time
Difference           = counted_closing_minor − ExpectedClosing
```

Inventory valuation and cost:

```
WAC per unit (after purchase):
  new_avg_cost_minor = round_half_up(
      (qty_on_hand_milli × avg_cost_minor + qty_in_milli × unit_cost_minor)
      / (qty_on_hand_milli + qty_in_milli) )
  (cost is stored per base unit in minor units; both quantities are milli-units,
   so their ratio cancels and the result stays in minor units. Internal math in
   Decimal; implemented in core/money.py:weighted_average_cost)

Recipe cost per 1 unit of product:
  recipe_cost_minor = round_half_up( Σ (ingredient_qty_milli / 1000 × ingredient_avg_cost_minor) )
                      + optional recipe.fixed_cost_minor

Order item COGS snapshot at close (cost_source):
  'simple'  → unit_cost_minor = product WAC at close time (fallback: cost_price_minor)
  'recipe'  → unit_cost_minor = recipe cost computed at close time
  'none'    → unit_cost_minor = product.cost_price_minor (manual cost, no stock movement)

InventoryValue(product) = qty_milli / 1000 × avg_cost_minor (HALF_UP)
```

Weekly report = ISO week (Monday start) containing `date`; monthly = calendar month.
Sales of a day belong to the **business date of the shift** they were paid in — a shift
opened Monday evening that closes 01:30 Tuesday keeps business date Monday. Refunds and
reversals affect the day they are recorded (cash accounting), never rewritten history.

## 8. Inventory & Stock Rules

- **S1.** Every stock change is a `stock_movements` ledger row with a signed delta and a
  cost snapshot. The ledger is immutable; corrections are opposite movements with a reason.
- **S2.** Stock levels are maintained transactionally (never recomputed lazily at read);
  a reconciliation check (startup + nightly) verifies levels against the ledger.
- **S3.** At order close: for each active item —
  - `stock_mode='simple'` → movement `sale` (−qty) at WAC;
  - `stock_mode='recipe'` → one `consumption` movement per recipe ingredient
    (−ingredient_qty × sold qty) at ingredient WAC;
  - `stock_mode='none'` → no movement.
  If any balance would go negative and `pos.allow_negative_stock` is off (default),
  close fails with `NEGATIVE_STOCK` listing the products. Close is atomic with payment
  finalization and receipt numbering.
- **S4.** Consumption happens **once per order, at close** — not at item-add, not per
  partial payment (avoids reversal churn while the table is still dining).
- **S5.** Opening balances (`opening` movements) are set via inventory adjustments.
- **S6.** Purchases create `purchase` movements, update WAC, and appear in inventory
  valuation — but never in expenses (E3).

## 9. Backup & Restore Strategy

- **B1.** Triggers: app start, before every Alembic migration, after every shift close,
  every 4 h while running, manual.
- **B2.** Method: `VACUUM INTO 'backups/cafepos-YYYYMMDD-HHMMSS.db'` (consistent, WAL-safe)
  + sidecar manifest JSON: `{ schema_version, created_at, sha256, row_counts }`.
- **B3.** Retention: newest 14 kept; older pruned at startup. Backup directory is inside
  the app data dir; user may copy backups to USB manually (Settings shows the path).
- **B4.** Restore (Settings → Restore):
  1. validate manifest: checksum + schema version ≤ current (reversible migrations only);
  2. refuse while a shift is open (prevent cross-restore cash inconsistency);
  3. stop writes → move live DB to `data/cafepos.pre-restore-{ts}.db` → copy backup in →
     restart sidecar → verify (health, row counts, reconciliation);
  4. audit the restore; on failure, roll back to the moved live DB automatically.
- **B5.** Backup creation and restore are both exercised by automated tests
  (E2E scenario 7): create data → backup → corrupt live DB → restore → assert equality.

## 10. Cash Shift Rules

- **C1.** One open shift at a time. All sales/refunds/cash expenses require an open shift
  (non-cash expenses may be recorded without one, dated by paid_at).
- **C2.** Shift close: require counted cash; compute expected from the ledger; store
  difference. Closing is atomic and triggers a backup (B1).
- **C3.** The business date is fixed at shift open (Asia/Bishkek local date) and applies
  to every transaction of the shift, even past midnight.

## 11. Telegram Reporting Rules

- **T1.** Daily report sent at `telegram.report_time` (local), containing the previous
  business day's figures (or today's if requested manually).
- **T2.** Owner authorization: only `telegram.owner_chat_id` receives messages; any other
  chat is ignored; token stored encrypted (DPAPI on Windows).
- **T3.** Offline outbox: every message is a durable row; retry with exponential backoff
  (1 → 2 → 4 → … → 60 min cap); dedup by UUID; per-attempt delivery log; messages survive
  restarts and are flushed on shutdown best-effort (durable anyway).
- **T4.** A daily report is enqueued exactly once per business date (dedup key
  `daily_report:{date}`) — no duplicates after retries or clock changes.

## 12. Data Protection Rules

- **DP1.** No production data in temp folders; only `%LOCALAPPDATA%\CafePOS\`.
- **DP2.** All destructive UI actions (cancel, void, refund, archive, restore) require
  confirmation and are audited.
- **DP3.** Audit log covers: settings changes, product/category edits, discounts,
  voids, cancellations, refunds, adjustments, purchases, expenses, shifts, restores.
- **DP4.** Backend binds loopback only; launch token required for every call.

## 13. Rule → Test Mapping (enforced in Phases 3–8)

| Rules | Test coverage |
|---|---|
| M1–M6, §7 formulas | `tests/unit/test_money.py`, `test_reports_finance.py` |
| O1–O6 | `tests/api/test_orders.py` + E2E scenario 1 |
| P1–P6 | `tests/api/test_payments.py` + E2E scenario 2 |
| R1–R5 | `tests/api/test_refunds.py` |
| D1–D3 | `tests/api/test_discounts.py` |
| E1–E4 | `tests/api/test_expenses.py` |
| S1–S6 | `tests/api/test_inventory.py` + E2E scenarios 3, 4 |
| C1–C3 | `tests/api/test_cash_shift.py` |
| T1–T4 | `tests/unit/test_outbox.py` + E2E scenario 6 |
| B1–B5 | `tests/integration/test_backup_restore.py` + E2E scenario 7 |
