# Stage 4–7 Verification — Refunds, Printing, Backups, RBAC

**Date:** 2026-12-02
**Scope:** master prompt Stages 4 (refunds/payment history), 5 (ESC/POS printing),
6 (backups), 7 (RBAC), plus the Stage 2 image endpoints and the Stage 3 shift-close UI
that they depend on.

## 1. Result summary

| Check | Command | Result |
|---|---|---|
| Backend suite | `cd backend && PYTHONPATH=. .venv/bin/python -m pytest -q` | **128 passed** |
| Frontend unit | `cd desktop && npm test` | **16 passed** |
| TypeScript | `cd desktop && npx tsc --noEmit` | **0 errors** |
| Production build | `cd desktop && npm run build` | **ok** (458 kB JS / 22.7 kB CSS) |
| Live smoke | `GET /api/v1/{dashboard,payments,print/jobs,backups}` as owner | **200 / 200 / 200 / 200** |
| Alembic | `alembic current` | `d4e9f6a2b031 (head)` |

No database rows were deleted or reset. The additive migration was applied to the live
`backend/data/cafepos.db`; Alembic created its usual pre-migration safety copy.

## 2. Dashboard 500 — cause and fix

`GET /api/v1/dashboard` returned 500 for a day with an active order containing items:

```
InvalidRequestError: The unique() method must be invoked on this Result,
as it contains results that include joined eager loads against collections
```

`report_service.dashboard` used `joinedload(Order.items)` and iterated `session.scalars`
without `.unique()`. Fixed with `.unique()`; collection eager loads in
`cash_service.shift_detail` and `order_service._order_query` were switched to
`selectinload` (the same latent failure appeared with multiple movements/payments).
The running dev server had been started without `--reload`, so it was restarted.

## 3. Stage 2 — product images

- `POST /products/{id}/image` (multipart, ≤5 MB, magic bytes JPG/PNG/WEBP), replace
  deletes the previous file; `DELETE /products/{id}/image` clears both DB and disk.
- Files live in `<data_dir>/images/products`; `GET /api/v1/media/products/{file}` serves
  them read-only via `StaticFiles` with `X-Content-Type-Options: nosniff`. Path traversal
  is rejected.
- `python-multipart` added to `backend/requirements.txt`.
- Tests: `tests/api/test_images.py` (8) — upload/serve, JPEG/WEBP, invalid/empty,
  oversize, replace cleanup, delete, unauthenticated, traversal.

## 4. Stage 4 — refunds & payment history

**Schema (new migration `d4e9f6a2b031`):**
`payments.created_by`; `refunds.payment_id`, `shift_id`, `restock`, `receipt_number`,
`business_date`, `created_by`; indexes on `refunds(order_id)` and `refunds(business_date)`.

**Rules implemented:**
- Refund never edits/deletes a payment; it is an additive reversal (§D-040).
- Refund total is capped at `Σ payments − Σ refunds` → `409 REFUND_EXCEEDED`.
- Requires an open shift → `409 NO_OPEN_SHIFT`; cash refunds write a negative
  `cash_movements` row (`type=refund`), so `expected_balance` and reports include them.
- Client UUID is an idempotency key (`201` replay returns the stored refund).
- Optional line items are validated against the order and already-refunded quantities;
  `restock=true` writes `sale_return` movements for simple products or recipe ingredients.
- Every created refund writes an audit row; `payments.created_by` lets history show the
  cashier.

**Endpoints:** `POST/GET /orders/{id}/refunds`, `GET /orders/{id}/payments`,
`GET /payments?from&to&method_id&q&limit`.

**UI:** new «История платежей» screen (linked from Финансы) with date/method/search
filters, refunded column, totals and a refund dialog (amount + required reason).
Tests: `tests/api/test_refunds.py` (8).

## 5. Stage 5 — ESC/POS printing

- Renderer: CP866, ESC/POS init/align/bold/double, 32 chars at 58 mm and 48 at 80 mm,
  wrapped product names, totals, payments, change, footer, feed + cut.
- Durable spool: `<data_dir>/print_queue/<stamp>-<id>.bin` + `.json` manifest with
  status (`printed` / `pending` / `rendered` / `failed`) and error.
- Windows RAW send via optional `pywin32` (conditional requirement); non-Windows renders
  only, which is what tests assert. Failures stay retryable.
- `auto_print` runs only after a newly created payment and is exception-guarded, so a
  printer problem cannot affect the sale. Printing never writes order/payment rows.
- Endpoints: `POST /print/receipts/{n}`, `POST /print/refunds/{id}`, `POST /print/test`,
  `GET /print/jobs`, `POST /print/jobs/{id}/retry`.
- Settings `printer`: `enabled`, `auto_print`, `queue_name`, `width_mm` (58/80),
  `copies` (1–5). UI adds both toggles and a test-print button; checkout and receipt
  preview print for real.
- Tests: `tests/api/test_printing.py` (6) — read-only payment state, 58 mm width,
  test/list/retry, refund slip, unauthenticated.

## 6. Stage 6 — backups

- `backup_scheduler` daemon checks every 60 s after a 30 s startup delay and creates a
  snapshot when `backup.interval_hours` has elapsed; `due_backup()` is a pure function
  used by tests.
- Retention is now age-based (`retention_days`) and only touches `manual`/`scheduled`
  backups. Pre-migration and pre-restore safety copies are never pruned.
- Existing checksum/manifest/integrity verification and restore flow are unchanged.
- Tests: `tests/unit/test_backup_scheduler.py` (2).

## 7. Stage 7 — RBAC

- Only `admin` and `cafe_owner` authenticate; a database row with any other role is
  rejected with `INVALID_PIN` (login) or `FORBIDDEN` (existing session), instead of
  raising a 500.
- Admin surface (`/admin/*`) rejects owners; owner surface (POS, refunds, printing,
  payment history, settings) rejects admins.
- Deactivating a user invalidates existing sessions on the next request.
- Tests: `tests/api/test_rbac_matrix.py` (4) plus the existing auth/security suites.

## 8. Known limitations / open items

- **Stage 8 (Tauri + Windows installer) is not started.** It cannot be built or verified
  on macOS; it needs `windows-latest` CI or a Windows VM. No placeholder shell was added.
- Physical ESC/POS printer output was not tested (no hardware). The code path for Windows
  RAW (`win32print`) is import-guarded and unverified on Windows.
- Refund restock semantics for recipe products return ingredients; COGS reporting uses
  the original sale snapshot and is not retroactively adjusted beyond the reversal.
- V-09 (no modal focus trap) is fixed: dialogs expose `role=dialog`/`aria-modal`, trap
  Tab/Shift+Tab, close on Escape and restore focus to the opener. V-07 (`−0`) and V-08
  (clipped placeholder) remain.
