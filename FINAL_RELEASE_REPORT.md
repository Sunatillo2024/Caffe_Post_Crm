# CafePOS — Final Audit & Release Report

**Date:** 2026-12-03
**Auditor:** automated audit of the repository at `CaffeCRM/`
**Verdict:** the **core application is operational**, and the **Tauri 2 desktop
shell, PyInstaller sidecar and NSIS packaging configuration are implemented and
verified on macOS**. A Windows `CafePOS-Setup.exe` has **not** been produced or
tested yet because the build host is macOS; the Windows build/acceptance steps
are defined in `docs/WINDOWS_BUILD.md`.

---

## 1. Overall status

| Area | Verdict |
|---|---|
| Backend business logic (orders, payments, refunds, shifts, reports, RBAC, tenancy) | ✅ Operational, 135 tests green |
| Frontend (React, Russian/Uzbek UI, all screens) | ✅ Operational, 20 unit + 5 E2E green, production build green |
| Database & migrations | ✅ Consistent (`g2b3c4d5e6f7` head, `alembic check` clean, `integrity_check=ok`, zero FK violations) |
| Product images, printing, backups | ✅ Implemented; printing/backup have hardware/portability caveats |
| Windows desktop shell + installer | ⚠️ **Configured and macOS-verified**: Tauri 2 shell, packaged onedir sidecar, release build, NSIS/CI config; no Windows `.exe` produced on macOS |
| Packaged offline acceptance run | ⚠️ **Partial**: packaged sidecar and release shell tested on macOS; Windows install/offline run not performed |

**Is CafePOS ready?** It is ready for a controlled local pilot when launched
from source, and the desktop packaging path is ready for its Windows build and
acceptance run. It is **not** yet verified as a hand-over Windows installer.

---

## 2. Feature audit

| Feature | Status | Evidence | Remaining work |
|---|---|---|---|
| Authentication | COMPLETE | `api/v1/auth.py`, PBKDF2 PIN hashing, hashed sessions, lockout, expiry; `tests/api/test_auth.py` | — |
| Admin | COMPLETE | `/admin/*` cafe/owner/user CRUD, `AdminDashboard.tsx`, RBAC tests | — |
| Cafe Owner | COMPLETE | `/owner/dashboard`, owner-scoped session, `homePath` consolidation; tests | — |
| Products | COMPLETE | CRUD, categories, availability, recipes; `test_catalog.py` | — |
| Food images | COMPLETE | `image_service.py`, multipart endpoints, magic-byte + 5 MB validation, static serving; `test_images.py` (8) | — |
| Orders | COMPLETE | open/items/void/bill/resume/cancel, stock consumption; `test_orders.py` | — |
| Payments | COMPLETE | idempotent UUID, atomic balance reservation, server-computed change; `test_payment_concurrency.py` | — |
| Refunds | COMPLETE | additive reversal, cap check, cash ledger row, restock, audit, FKs; `test_refunds.py` (8) + concurrency test | — |
| Cash shifts | COMPLETE | one open shift, atomic close, counted/expected/difference/comment; `test_cash.py`, UI | — |
| Reports | COMPLETE | summary/products/cash + daily/weekly/monthly UI | — |
| Receipt printing | PARTIAL | ESC/POS 58/80 mm, CP866, durable spool, auto-print, installed-printer discovery, Russian error/report UI; `test_printing.py`; see `docs/WINDOWS_PRINTER.md` | Windows host + physical printer test still unverified |
| Backup | PARTIAL | SQLite snapshot API, manifest, checksum, scheduler, age retention; `test_backups.py`, `test_backup_scheduler.py` | Product images are not inside the backup artifact |
| Restore | PARTIAL | checksum + integrity validation, pre-restore copy, WAL/SHM handling | Restores DB only; images stay in place; sidecar restart still manual |
| Russian UI | PARTIAL | centralized `t()`, all screens/nav Russian; `index.html lang="ru"` | Backend validation/error `detail` strings are still Uzbek and surface in toasts |
| Offline mode | PARTIAL | no external asset URLs; no outbound HTTP calls in `backend/app`; images local | Packaged offline acceptance run not possible (no package) |
| Windows desktop | CONFIGURED + macOS-VERIFIED | `desktop/src-tauri/`, PyInstaller spec, NSIS config, Windows CI; release shell + packaged sidecar run on macOS; see `docs/WINDOWS_BUILD.md` | Run the Windows build and install/uninstall/offline acceptance |
| Database migrations | COMPLETE | `alembic current` = `e7a1b2c3d4e5 (head)`, `alembic check` clean | — |
| Desktop configuration | NOT IMPLEMENTED | no desktop config files | Same as Windows desktop |

---

## 3. Bugs found and fixed during this audit

1. **Dashboard HTTP 500 (critical startup UX).**
   `report_service.dashboard()` iterated a `joinedload(Order.items)` result
   without `.unique()`, raising `InvalidRequestError` whenever an active order
   had items. Added `.unique()`; collection loads in `cash_service` and
   `order_service` were switched to `selectinload`. Verified live: `200`.
2. **Alembic schema drift (data integrity).**
   `refunds.payment_id`/`shift_id` were plain integers in migration
   `d4e9f6a2b031` while the ORM declared foreign keys. Added migration
   `e7a1b2c3d4e5`, applied to the live DB (Alembic created a pre-migration
   backup). `alembic check` now reports no new operations.
3. **Refund race (financial integrity).**
   Two concurrent refunds could both pass `captured − refunded` before either
   inserted. `create_refund` now takes the order write/row lock before reading
   the ledger. Added a real-server race test: 6 000 + 6 000 against a 10 000
   capture yields exactly one `201` + one `409 REFUND_EXCEEDED`.
4. **Stray role caused HTTP 500.**
   A user row with role `cashier` made `UserOut` validation fail during login.
   Login now rejects any role outside `admin`/`cafe_owner` with `INVALID_PIN`;
   an existing session with such a role gets `403 FORBIDDEN`.
5. **Uzbek fallback errors in Russian UI.** `api.ts` network/HTTP fallbacks were
   translated and moved into `i18n.ts`.
6. **Modal accessibility (V-09).** Dialogs now use `role=dialog`,
   `aria-modal`, trap Tab/Shift+Tab, close on Escape and restore focus.
7. **`−0` display (V-07).** Minus prefixes are emitted only for non-zero values.
8. **E2E suite was stale.** Playwright selectors still targeted the old Uzbek
   UI; updated to the Russian labels/screens. **5/5 now pass.**

---

## 4. Security findings

| Severity | Finding | Status |
|---|---|---|
| HIGH | No desktop shell ⇒ release cannot inject a per-launch API token; the source fallback is `dev-token` | Open — blocks packaging |
| HIGH | Seeded dev PINs (`0000` admin, `1010` owner) and the dev DB must not ship in a release | Open — release step must provision real PINs and an empty DB |
| MEDIUM | Product images are served without a session token (loopback-only, `nosniff`) | Accepted (non-sensitive menu photos) |
| MEDIUM | Backups are unencrypted local files | Accepted for offline single-user; document storage permissions |
| LOW | `/openapi.json` and `/docs` are enabled on the loopback sidecar | Acceptable; can be disabled in release |
| GOOD | PINs are PBKDF2-hashed; sessions stored as SHA-256 digests with expiry/revocation; login lockout; server-side RBAC; deactivation revokes sessions | Verified by tests |

No authentication bypass, cross-role access, or payment-total error was found
in the audited code.

---

## 5. Quality checks — actual commands and results

| Check | Command | Result |
|---|---|---|
| Backend tests | `cd backend && PYTHONPATH=. .venv/bin/python -m pytest -o addopts="" -q` | **139 passed**, 1 warning |
| Ruff | `cd backend && .venv/bin/ruff check app tests` | **All checks passed** |
| Alembic head | `.venv/bin/alembic current` | `e7a1b2c3d4e5 (head)` |
| Alembic drift | `.venv/bin/alembic check` | **No new upgrade operations detected** |
| DB integrity | `PRAGMA integrity_check` on `backend/data/cafepos.db` | `ok` |
| Foreign keys | `PRAGMA foreign_key_check` | `[]` (no violations) |
| TypeScript | `cd desktop && npx tsc --noEmit` | **0 errors** |
| Frontend unit | `npm test` | **44 passed** |
| E2E | `npm run e2e` (real temp backend + Vite, Chrome) | **8 passed** |
| Production build | `npm run build` | **ok** — 459.15 kB JS (129.03 kB gzip), 22.71 kB CSS |

The live database was **not reset**. Before/after counts: users 4, cafes 3,
products 11, orders 3, order_items 7, payments 2, refunds 0, shifts 3,
cash_movements 5, audit_log 101. The new migration's backup is in
`backend/data/backups/`.

Playwright note: the suite runs with the installed **Chrome channel**, not a
bundled Chromium; on CI install Chrome or change `channel` in
`desktop/playwright.config.ts`.

---

## 6. Windows build result

**Installer not generated** because the build host is macOS; Tauri/NSIS Windows
targets and PyInstaller Windows binaries are not cross-compiled here. The
packaging implementation itself is complete:

- Tauri 2 shell in `desktop/src-tauri/` with random per-launch token, dynamic
  loopback port, handshake/health wait, single-instance lock, AppData
  initialization, `CREATE_NO_WINDOW` spawn and graceful `/shutdown`.
- PyInstaller **onedir** sidecar (`backend/cafepos-backend.spec`) bundling
  Alembic data and pywin32 hidden imports.
- NSIS per-machine installer config, embedded offline WebView2 bootstrap,
  desktop/Start Menu shortcuts and uninstaller.
- `scripts/build-sidecar.ps1`, `scripts/build-windows.ps1` and
  `.github/workflows/windows-package.yml` for the Windows build.
- Data lives in `%APPDATA%\CafePOS`; install/upgrade/uninstall never delete it.
- Verified on macOS: packaged sidecar handshake/health/migrations/integrity,
  graceful shutdown and restart persistence; Tauri dev shell; **release** shell
  resolving the sidecar from the resource layout; `npx tauri build --no-bundle`.
- Not verified: the Windows `.exe`, NSIS install/uninstall, offline install and
  physical printing. Exact commands and acceptance checklist:
  **`docs/WINDOWS_BUILD.md`**.

---

## 7. Offline verification

- Source scan: **no external URLs** in `desktop/src`, `index.html` or styles; no
  `requests`/`httpx`/`urllib` calls in `backend/app`. Product images are served
  from the local data directory.
- Local end-to-end flow (login → shift → order → product → cash payment →
  history → receipt → reports) was exercised by Playwright against a temp
  backend and passed.
- The packaged sidecar and release shell were run locally with no outbound
  calls; all assets are bundled. A true **air-gapped Windows installer** run was
  **not performed** because no Windows package exists. The offline checklist in
  `docs/WINDOWS_BUILD.md` §7 (install, launch, restart, restore, image
  persistence) remains unverified and must be executed on the Windows build
  host.

---

## 8. Known limitations

1. The Windows installer is unbuilt/untested on Windows; macOS release path is
   verified.
2. Physical ESC/POS printing untested; Windows `win32print` path unverified.
3. Backups contain the SQLite DB + manifest but **not** product images.
4. Backend validation/error messages are Uzbek; the rest of the UI is Russian.
5. Restore replaces the DB; the app must be restarted afterwards.
6. V-08 (clipped placeholder) is unverified visually.
7. Telegram has settings/outbox but no delivery worker (Phase 7 partial).

---

## 9. How to run the current application (source, not an installer)

```bash
# terminal 1 — backend
cd backend
PYTHONPATH=. .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8010

# terminal 2 — frontend
cd desktop
npm run dev          # http://127.0.0.1:5173

# PINs in the seeded development database
# owner: 1010    admin: 0000
```

These development PINs and the `dev-token` fallback are **not** acceptable for
a production handover; they must be replaced when the desktop shell and
release provisioning are implemented.

---

## 11. Multi-cafe isolation update (2026-12-03)

- **Schema:** `cafe_id NOT NULL REFERENCES cafes(id)` (indexed) on every
  business table; `(cafe_id, key)` settings/counters; per-cafe uniqueness for
  table numbers, category/method/expense/supplier names; one open shift per cafe.
- **Historical data:** approved mapping to **demo** (#4). After migration the
  live database keeps 4 cafes, 11 products, 10 tables, 5 orders and 3 payments,
  all with `cafe_id=4`; `PRAGMA foreign_key_check` empty and
  `PRAGMA integrity_check` = `ok`. Automatic pre-migration backup plus manual
  copies are in `backend/data/backups/`.
- **Runtime:** the bound cafe comes only from the session; cross-cafe ids are
  404. New cafes start with zero orders/revenue and their own settings, payment
  methods and expense categories. Backups are admin-only because a snapshot
  contains every cafe.
- **UI:** table CRUD (number/name/capacity/status/search, guarded deletion),
  photo menu cards, KGS formatting (`1 500 сом` / `1 500 so'm`), and an admin
  per-cafe metrics panel.
- **Verified after the change:** 139 backend tests (including the isolation
  suites), 44 Vitest tests, 8/8 Playwright E2E, Ruff clean, `tsc` clean,
  production build ok, live migration integrity checks ok.
- **Not verified:** physical ESC/POS printing and Windows packaging remain
  out of scope for this host (see §6).

## 10. Final answers

- **Is CafePOS ready?** The business core is ready for a supervised local
  pilot; the desktop packaging path is implemented and macOS-verified but still
  needs its Windows installer acceptance run.
- **What is still missing?** The Windows `.exe` build/install test, physical
  printer verification, code signing, backups including images, and Russian
  backend error messages.
- **Did all tests pass?** Yes for everything executed: **139 backend**, **44
  frontend unit**, **8 Playwright E2E**, Ruff clean, `tsc` clean, production
  build ok, live DB integrity `ok` with no FK violations. Windows execution was
  not performed.
- **Was the Windows .exe generated?** **No.** The host is macOS; the exact
  reproducible Windows procedure is in `docs/WINDOWS_BUILD.md`.
- **Where is the actual installer?** There is none yet. The expected output is
  `desktop/src-tauri/target/release/bundle/nsis/CafePOS_0.4.1_x64-setup.exe`,
  copied to `CafePOS-Setup.exe` by `scripts/build-windows.ps1`.
- **Can it operate offline?** The code path is offline-only and has no external
  network calls; the packaged sidecar and release shell were exercised locally.
  A Windows air-gapped install was **not** verified because no Windows package
  exists.
