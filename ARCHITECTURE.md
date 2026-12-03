# CafePOS — System Architecture

**Phase:** 1 — Architecture
**Date:** 2026-12-01
**Status:** COMPLETE

---

## 1. System Overview

CafePOS is a single-machine, offline-first desktop application. A Tauri 2 shell hosts a
React frontend and spawns a Python (FastAPI) sidecar backend that owns all business
logic, financial calculations, and data. Storage is a single SQLite file in a stable
application-data directory. The only network consumer is the Telegram bot used for
owner reporting.

```
┌────────────────────────────  Windows 10 desktop (customer PC)  ────────────────────────────┐
│                                                                                              │
│  ┌──────────────────────────  Tauri 2 shell (Rust, ~5 MB)  ──────────────────────────────┐  │
│  │   Spawns & supervises sidecar · injects token/port · single-instance · graceful kill  │  │
│  │                                                                                        │  │
│  │   ┌─────────────────────────────┐      ┌────────────────────────────────────────┐     │  │
│  │   │   WebView2                   │      │   Python sidecar (PyInstaller onedir) │     │  │
│  │   │   React + TypeScript (Vite)  │ HTTP │   FastAPI + Uvicorn (1 worker)        │     │  │
│  │   │   → UI, input, receipts      │─────▶│   → SQLAlchemy 2 + Alembic            │     │  │
│  │   │                             │ 127. │   → aiogram 3 (Telegram, async task)   │     │  │
│  │   │                             │ 0.0.1│   → ESC/POS receipts via win32print     │     │  │
│  │   └─────────────────────────────┘      └──────────────┬─────────────────────────┘     │  │
│  │                                                       │                                 │  │
│  └───────────────────────────────────────────────────────┼─────────────────────────────────┘  │
│                                                          ▼                                   │
│                          SQLite (WAL, FK ON)  ·  backups/  ·  logs/                         │
│                          %LOCALAPPDATA%\CafePOS\data\cafepos.db                              │
└──────────────────────────────────────────────────────────────────────────────────────────────┘
                              │ internet (optional, only for Telegram)
                              ▼
                    Telegram Bot API  →  owner chat (daily reports)
```

## 2. Runtime Data Locations (Windows)

| Path | Content | Notes |
|---|---|---|
| `%APPDATA%\CafePOS\cafepos.db` | SQLite database (WAL files alongside) | Created by the sidecar; survives reinstall; no admin needed at runtime |
| `%APPDATA%\CafePOS\backups\` | Automatic backups (`cafepos-YYYYMMDD-HHMMSS.db`) + manifests | Retention-managed |
| `%APPDATA%\CafePOS\images\products\` | Product photos | Served locally, never uploaded |
| `%APPDATA%\CafePOS\print_queue\` | Durable ESC/POS jobs + manifests | Survives a crash and can be retried |
| `%APPDATA%\CafePOS\logs\` | Backend + sidecar logs | Never contain secrets/tokens |
| Program Files (installer) | App binaries (frontend assets, sidecar `_internal`, DLLs) | Read-only at runtime; uninstaller removes only these |

On macOS (development), the same layout lives under `~/Library/Application Support/CafePOS/`.
The shell passes the resolved path to the sidecar as `CAFEPOS_DATA_DIR`; the
`CAFEPOS_APP_DATA_DIR` environment variable overrides it for tests only.

## 3. Monorepo Folder Structure

```
CaffeCRM/
├── backend/                        # Python sidecar
│   ├── app/
│   │   ├── main.py                 # FastAPI app, lifespan (migrate, seed, bot, schedulers)
│   │   ├── config.py               # env-driven configuration
│   │   ├── api/                    # HTTP layer (routers only — no business logic)
│   │   │   ├── deps.py             # token auth dependency, DB session dependency
│   │   │   └── v1/
│   │   │       ├── system.py  tables.py  catalog.py  cash.py
│   │   │       ├── settings.py  backups.py
│   │   │       └── (later phases: orders.py payments.py inventory.py
│   │   │           expenses.py reports.py telegram.py)
│   │   ├── core/
│   │   │   ├── money.py            # Decimal helpers, rounding policy (single source of truth)
│   │   │   ├── idempotency.py      # idempotency-key enforcement
│   │   │   ├── security.py         # constant-time token check, PIN hashing, DPAPI helpers
│   │   │   └── logging.py          # rotating logs, redaction
│   │   ├── db/
│   │   │   ├── base.py  session.py # engine, WAL/FK pragmas, session factory
│   │   │   └── counters.py         # transactional per-day receipt numbering
│   │   ├── models/                 # SQLAlchemy ORM models (one file per aggregate)
│   │   │   ├── catalog.py  orders.py  payments.py  cash.py  expenses.py
│   │   │   ├── stock.py  purchases.py  telegram.py  system.py
│   │   ├── schemas/                # Pydantic request/response models (mirror models/)
│   │   ├── services/               # ALL business rules live here
│   │   │   ├── order_service.py  payment_service.py  stock_service.py
│   │   │   ├── recipe_service.py  cash_service.py  expense_service.py
│   │   │   ├── report_service.py  backup_service.py  telegram_service.py
│   │   │   ├── receipt_service.py  settings_service.py
│   │   ├── receipts/               # ESC/POS command builders (80/58mm profiles)
│   │   └── telegram/               # bot, outbox sender, daily-report scheduler
│   ├── alembic/                    # migrations + env.py (pre-backup before upgrade)
│   ├── alembic.ini
│   ├── tests/
│   │   ├── unit/                   # services, money, recipes, outbox
│   │   ├── integration/            # DB round-trips, backup/restore
│   │   └── api/                    # endpoint tests incl. E2E scenarios 1–7
│   ├── pyproject.toml              # deps, tool config (ruff, mypy, pytest)
│   └── requirements.txt            # pinned (lock)
├── desktop/                        # Tauri 2 + React + TypeScript + Vite
│   ├── src/                        # React app (features/, components/, api/, stores/, i18n/)
│   ├── src-tauri/                  # Rust shell: sidecar supervision, handshake, shutdown
│   ├── binaries/                   # PyInstaller sidecar artifacts (CI-placed)
│   ├── package.json  vite.config.ts  index.html
├── docs/                           # generated artifacts, screenshots (Phase 2+)
├── scripts/                        # dev helpers (run-dev, seed, build-sidecar)
├── .github/workflows/
│   ├── test.yml                    # backend pytest + frontend vitest on every push
│   └── windows-package.yml         # Phase 9: PyInstaller + Tauri NSIS on windows-latest
├── DISCOVERY.md  ARCHITECTURE.md  DATABASE_SCHEMA.md  API_CONTRACT.md  BUSINESS_RULES.md
└── PROJECT_STATUS.md  DECISIONS.md  TASKS.md  CHANGELOG.md  OPEN_QUESTIONS.md
```

## 4. Process Model — Tauri ↔ Sidecar Lifecycle

1. **Spawn:** Rust shell launches `cafepos-backend.exe` with env:
   `CAFEPOS_DATA_DIR`, `CAFEPOS_API_TOKEN` (random per launch, 32 bytes), `CAFEPOS_LOG_DIR`, `CAFEPOS_PORT=0`.
2. **Handshake:** backend performs migration check (pre-backup → migrate → seed), binds
   `127.0.0.1` on an OS-assigned port, prints one JSON line to stdout:
   `{"event":"ready","port":54321,"version":"0.4.1"}`.
3. **Ready:** shell reads the stdout line, polls `GET /api/v1/health` with the launch token
   for up to 25 s, then exposes port+token to the frontend through the Tauri
   `backend_info` command (no token is ever written to disk).
4. **Steady state:** single Uvicorn worker, no reload; aiogram long-polling runs as an
   asyncio task inside the same process; daily-report scheduler ticks every 60 s.
5. **Shutdown:** on app exit, shell calls `POST /api/shutdown` (token) → backend stops the
   bot, flushes the outbox, runs a final backup if due, closes SQLite cleanly (WAL
   checkpoint), exits 0. Shell force-kills after a 5 s grace period.
6. **Crash recovery:** if the sidecar exits unexpectedly while the app is running, the shell
   restarts it with exponential backoff (max 3 attempts/60 s), then shows an error state
   with log access. Data integrity is guaranteed by WAL + transactional writes.
7. **Single instance:** Tauri single-instance plugin; second launch focuses the window.

## 5. Security Model

| Concern | Approach |
|---|---|
| API exposure | Uvicorn binds `127.0.0.1` only; random port per launch |
| API auth | `X-CafePOS-Token` header, constant-time compare against launch token (env-injected, never persisted) |
| Telegram token | Stored encrypted with Windows DPAPI (`win32crypt`); on dev macOS fallback to chmod-600 file with warning log; never logged |
| Discount PIN | Optional admin PIN (argon2 hash in settings); required for discounts/cancellations/refunds when enabled |
| Secrets in logs | Log redaction filter; tokens/PINs never logged |
| SQLite | WAL + `synchronous=NORMAL`, FK enforcement ON, `busy_timeout` 5 s |

## 5.1 Multi-cafe tenant isolation

CafePOS hosts several independent cafes in one local database. Isolation is
enforced on the server, not in the UI:

- Every business row carries `cafe_id NOT NULL REFERENCES cafes(id)`; settings
  and receipt counters are keyed by `(cafe_id, key)`.
- `require_cafe_owner` reads `cafe_id` from the authenticated session account
  and binds it to `session.info`. Services use `tenant.scoped()` / `tenant.get_scoped()`,
  so a foreign row is indistinguishable from a missing one (404).
- The SQLAlchemy session is shared with the endpoint by FastAPI, so the binding
  survives threadpool execution (a ContextVar would not). No request body or
  path parameter can widen the scope.
- Admin routes are the only cross-cafe surface; `/admin/cafes/stats` reports
  per-cafe totals separately.
- Database snapshots and restores are admin-only because a snapshot contains
  every cafe's data. Owner-readable audit entries and print jobs are filtered
  by the bound cafe as well.

## 5.2 Smart on-screen keyboard (frontend)

Touchscreen-first operation is provided by one global keyboard manager
(`desktop/src/components/keyboard/`), not per-page widgets:

- `VirtualKeyboardProvider` (mounted once inside `HashRouter` in `App.tsx`)
  watches focus/pointer/click at the document level, resolves the required
  keyboard from `data-vk`, `type` and `inputmode`, and renders a single panel.
- RU (ЙЦУКЕН) and EN (QWERTY) layouts live in `layouts.ts`; numeric, decimal
  and phone modes share `keyboardUtils.ts`, which writes through the native
  value setter and a bubbling `input` event so controlled React inputs,
  validation and form state remain unchanged.
- Pointer-pressed fields open the keyboard on `click` (the bottom-docked panel
  could otherwise swallow the press); Tab/programmatic focus opens at once.
  The page and modals reserve `--vk-h`, and the field is scrolled above it.
- Escape hides the keyboard without closing a modal; Enter moves to the next
  field or dismisses; RU/EN and Shift/Caps are panel controls and the language
  is remembered in `sessionStorage`. The login PIN keeps its dedicated keypad.

## 6. Data & Concurrency Design

- **SQLite, WAL mode:** concurrent reads during writes; single writer — fine for one cashier.
- **Foreign keys ON** at connection level (SQLAlchemy `PRAGMA` on connect).
- **Transactions:** every financial operation is one atomic transaction (payment + order
  status + cash movement + stock movements + counter increment).
- **Money:** integer minor units (tyiyn) in DB and API; `Decimal` only for intermediate
  math in `core/money.py`; rounding HALF_UP, centralized. No floats anywhere in financial paths.
- **Quantities:** integer milli-units (3 decimals → gram precision for kg).
- **Immutable history:** orders/payments/stock movements are never deleted or mutated
  destructively; corrections are reversal records (voids, refunds, adjustment movements).
- **Idempotency:** orders and payments carry client-generated UUID keys with unique
  constraints; replaying a request returns the original result (double-click-safe).
- **Time:** business timestamps stored as local ISO-8601 with `+06:00` offset
  (Asia/Bishkek). Business date comes from the open cash shift (§BUSINESS_RULES).

## 7. Hardware Compatibility Review (target: i5-3210M, 8 GB, SSD, 1366×768)

| Resource | Budget | Design measure |
|---|---|---|
| RAM | < 400 MB total | Uvicorn 1 worker + aiogram in-process ≈ 120–160 MB RSS; PyInstaller onedir (no unpack burst); React bundle < 2 MB gzipped; SQLAlchemy session-per-request; no pandas/numpy |
| CPU | Idle ≈ 0 %; peaks < 20 % | SQLite queries on ~10⁵ rows/year are milliseconds; ESC/POS generation is string building; Vite production bundle, no heavy JS runtime work; async I/O |
| Startup | < 8 s to usable UI | onedir sidecar (no onefile extraction), migration no-op fast path, WebView2 dominates; handshake polling parallel to UI boot |
| Disk | DB ≈ < 10 MB/year; backups ≈ 14 × 10 MB worst case | `VACUUM INTO` backups, retention 14 days, prune on start |
| Display | 1366×768 | UI safe area 1280×720; scrollable panels; min font 13 px; sidebar navigation |

**Verdict:** architecture fits the target comfortably. The only heavyweight step
(WebView2 launch) is unavoidable and preinstalled/bootstrapped.

## 8. Key Architecture Decisions

| ID | Decision |
|---|---|
| AD-1 | Monorepo: `backend/` + `desktop/`; backend is the single source of truth for all money/stock math |
| AD-2 | Money = integer minor units (KGS tyiyn) end-to-end; Decimal only in `core/money.py` |
| AD-3 | Quantities = integer milli-units (3 dp) |
| AD-4 | Unified product model: every sellable product is a `products` row with `stock_mode ∈ {none, simple, recipe}`; recipe ingredients are simple products (see DATABASE_SCHEMA) |
| AD-5 | COGS computed from stock movements (sale/consumption) with snapshot unit costs — one source, no double counting |
| AD-6 | Stock valuation: weighted average cost per product, maintained transactionally in `stock_levels` |
| AD-7 | Stock consumption happens at order close (full payment), validated as soft warning at order save |
| AD-8 | Cash accounting via immutable `cash_movements` ledger; expected vs counted closing balance reconciliation |
| AD-9 | Receipts: ESC/POS generated by backend, printed via Windows printer queue RAW (`win32print`) |
| AD-10 | Telegram: SQLite outbox + retry + dedup; bot runs in-process as asyncio task |
| AD-11 | Windows packaging on GitHub Actions `windows-latest` (PyInstaller onedir + Tauri NSIS + WebView2 bootstrapper); macOS is dev/test only |
| AD-12 | Docker Compose: **not used** — adds no value for a single-process SQLite app; CI runners run natively |

Full rationale log: `DECISIONS.md`.

## 9. Offline-First Guarantees

- POS, tables, orders, payments, products, inventory, expenses, reports, receipts, backups:
  **zero network calls** — everything touches only the local SQLite file.
- Telegram: send attempts via outbox with exponential backoff (1 → 2 → 4 → … → 60 min cap);
  messages persist across restarts; dedup by UUID; delivery log for the owner.
- Recording a sale never awaits or depends on any network I/O.

## 10. Backup & Restore Strategy (summary — full rules in BUSINESS_RULES.md §9)

- **Trigger points:** app start, before every Alembic migration, after every cash shift
  close, every 4 h while running, and manual (Settings → Backup).
- **Method:** `VACUUM INTO` (consistent snapshot, WAL-safe) → `cafepos-YYYYMMDD-HHMMSS.db`
  + JSON manifest (schema version, checksum, row counts).
- **Retention:** keep 14 newest, prune older on start.
- **Restore:** Settings → Restore: validate manifest + checksum + schema version → stop
  writes → move live DB aside (`*.pre-restore`) → copy backup in → restart backend →
  verify (health + row counts). Restore is itself audited.
- **Verification:** CI test does backup → corrupt live DB → restore → assert data equality
  (E2E scenario 7).
