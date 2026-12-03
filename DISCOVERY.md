# CafePOS — Phase 0: Technical Discovery Report

**Date:** 2026-12-01
**Phase:** 0 — Discovery
**Status:** COMPLETE — awaiting approval before Phase 1

---

## 1. Executive Summary

The CafePOS repository was empty at the start of Phase 0. This is a greenfield build.
The development machine is an Apple Silicon MacBook Pro, while the production target is
a 2012-era Windows 10 desktop. This mismatch has one major consequence:

> **Windows application packaging cannot be produced on this macOS machine.**
> Neither PyInstaller (Python sidecar) nor Tauri v2 (NSIS installer) supports
> cross-compilation to Windows from macOS in a supported, reliable way.
> Phase 9 packaging must therefore run on Windows CI (GitHub Actions) or on a
> Windows build machine.

Everything else (full development, testing, UI, backend, offline behavior, and all
automated tests) can be done on this machine.

---

## 2. Repository Inspection

| Item | Result |
|---|---|
| Location | `/Users/macbook/Desktop/CaffeCRM` |
| Existing code | **None** — directory was empty |
| Git repository | None — initialized in Phase 0 (`main` branch) |
| Existing docs | None |
| Existing database | None |

Greenfield project. No migration, compatibility, or legacy constraints.

## 3. Development Environment (this machine)

| Component | Version / Status | Notes |
|---|---|---|
| OS | macOS 27.0.1 (ARM64, Apple Silicon) | Not Windows |
| CPU / RAM | Apple Silicon / 16 GB | Dev machine is faster than target |
| Disk free | ~129 GB | Sufficient |
| Python | 3.11.9 (`/Library/Frameworks/...`) | Framework install; `venv` works; `pip 26.3` |
| `uv` | available (`~/.local/bin/uv`) | Fast venv/package manager (optional use) |
| Node.js | v24.21.0 | Meets Tauri v2 requirement (≥ 18) |
| npm | 11.19.0 | OK |
| Rust | 1.99.0 (stable-aarch64-apple-darwin) | Installed targets: apple + Android only. **No Windows target installed.** |
| Xcode | Full Xcode + CLT (xcrun 72) | Required for macOS Rust linking — present |
| Docker | Docker Desktop 29.7.2 + Compose v5.4.0 | Linux containers only (ARM). Usable for optional backend dev testing; **cannot build Windows binaries** |
| Git | 2.54.0 | OK |
| Internet | Working (PyPI, npm, crates reachable) | Dev machine has internet; **target machine may not** |
| Python backend deps | fastapi, pydantic, uvicorn present globally; **SQLAlchemy, alembic, aiogram, pyinstaller NOT installed** | Will be installed into a project venv |
| Tauri CLI | Not installed | Will be added as npm dev dependency |

## 4. Windows Target Requirements

| Item | Requirement | Impact |
|---|---|---|
| OS | Windows 10 Pro 64-bit | Tauri 2 requires Win10 1809+ — OK |
| CPU | Intel Core i5-3210M (2-core/4-thread, 2012 Ivy Bridge) | **Very slow by modern standards.** Backend must stay lightweight; avoid heavy report libraries (no pandas). SQLite + SQLAlchemy is fine |
| RAM | 8 GB DDR3 | Application budget target: **< 400 MB** total (WebView2 UI + Python sidecar). Avoid data-heavy in-memory operations |
| Disk | SSD | Fast SQLite; backups cheap |
| Resolution | 1366×768 (typical for this monoblock) | UI must fit comfortably at 1366×768; design safe area 1280×720 |
| WebView2 Runtime | Required by Tauri 2 | Win10 usually receives it via Windows Update/Edge. **Installer must include the WebView2 bootstrapper** as fallback |
| MSVC Runtime | Required by PyInstaller-built sidecar | Bundle VC++ runtime via PyInstaller flags or installer |
| Keyboard/input | Single cashier, likely RU/US keyboard layout | Uzbek (Latin) UI labels; avoid dead-key issues |
| Peripherals | ESC/POS receipt printer | Connection type **unknown** — see Open Questions |
| Internet | **Unreliable/absent** | Offline-first architecture is mandatory |
| Admin rights | Installer runs as admin (NSIS) | App data written to per-user directory |

### Target machine compatibility checklist (to verify on-site in Phase 9)
- [ ] Windows 10 Pro 64-bit, fully updated
- [ ] WebView2 Runtime version (or bootstrapper executed)
- [ ] Printer driver installed; printer visible in Windows printer queue
- [ ] Stable wall power / no sleep during cashier shift
- [ ] Time zone: Asia/Bishkek (UTC+6)

## 5. Tauri Prerequisites

| Prerequisite | Dev machine | Windows build machine | Notes |
|---|---|---|---|
| Rust toolchain | ✅ stable | ✅ (CI installs) | |
| `x86_64-pc-windows-msvc` target | ❌ not installed | ✅ | Only needed on Windows build host |
| Node ≥ 18 | ✅ v24 | ✅ (CI) | |
| NSIS (installer) | ❌ | ✅ (Tauri bundles it on Windows) | |
| WiX (MSI) | ❌ | ✅ (optional) | NSIS chosen as primary |
| WebView2 | n/a (uses WKWebView on macOS) | ✅ bootstrapper | |
| Code signing cert | n/a | ❌ none | Unsigned exe → SmartScreen warning on first run. Acceptable for single-device deployment; document mitigation |

**Conclusion:** Tauri development (dev mode, UI work, frontend tests) happens on macOS.
Windows packaging happens on Windows CI (GitHub Actions `windows-latest` runner) with
the `x86_64-pc-windows-msvc` Rust target and NSIS.

## 6. Python / Node Version Decisions

| Component | Dev | Windows sidecar | Rationale |
|---|---|---|---|
| Python | 3.11.9 (already installed) | **3.12.x (recommended) or 3.11.x** | 3.11/3.12 have mature PyInstaller + wheel support for all chosen deps (SQLAlchemy 2, FastAPI, aiogram 3, pydantic v2). Final pin in Phase 3; keep dev/test in the same minor version as the packaged sidecar |
| Node | 24.x | — | Frontend is bundled by Vite; Node not shipped |
| PyInstaller | — | latest stable, **onedir mode** | Onedir = faster startup + lower RAM on the 2012 CPU; onefile unpack overhead is measurable on that hardware |

## 7. Printer Connection Type

**Status: UNKNOWN — must be resolved with the cafe owner (OPEN_QUESTIONS.md #1).**

The spec states "ESC/POS-compatible receipt printer is available" but not how it is connected.
Options and their handling:

| Connection | Likelihood | Windows printing path |
|---|---|---|
| USB (vendor driver) | High | Print through **Windows printer queue** via `win32print` RAW (`pywin32`) in the backend. Most reliable — no USB low-level driver needed |
| Network / Ethernet | Medium | Same queue-based approach; queue points at TCP/IP port |
| Direct USB (no vendor driver) | Low | Requires libusb/raw ESC-POS streaming; more fragile on Windows |
| COM/Serial | Low | ESC/POS over serial |

**Recommended default:** print to a configurable named Windows printer queue (RAW pass-through).
The backend will ship ESC/POS generation; queue name is a Setting. If the printer model has
vendor drivers, this works for all connection types uniformly.

## 8. Key Assumptions (to be confirmed)

| # | Assumption | Risk if wrong |
|---|---|---|
| A1 | Single cashier/administrator user; no multi-user auth needed (PIN lock optional) | Low — spec confirms |
| A2 | Printer is connected and visible as a Windows printer | Medium — verification needed in Phase 9 |
| A3 | Cafe operates in Asia/Bishkek time (UTC+6); all business dates in local time | Low |
| A4 | Telegram bot for the owner only (one chat ID), reports only — no ordering via Telegram | Low — spec confirms |
| A5 | 10 tables, fixed set, no table CRUD needed in v1 (configurable later) | Low — spec confirms |
| A6 | KGS has 2 decimal places (tyiyn). No fractional units sold (e.g., 0.5 kg is allowed via decimal quantity where product is sold by weight — default: whole units + explicit decimal support) | Medium — clarify units policy |
| A7 | Inventory may go negative only if explicitly permitted in settings (default: forbid) | Low |
| A8 | Discounts are applied per order (or per item), require admin permission | Low — spec confirms |
| A9 | Backups: automatic local only (no cloud) — USB/cloud copy is a manual user action | Low |
| A10 | Windows build done via GitHub Actions on `windows-latest`; artifacts downloaded and installed on-site | Medium — requires GitHub repo + internet at build time (dev side has it) |

## 9. Constraints

1. **No Windows build capability on dev machine** → CI-based packaging (documented in §5).
2. **Old target hardware** → memory/CPU budget enforced; SQLite WAL; no heavy dependencies.
3. **Offline-first** → POS/payments/inventory/reports/printing must never touch the network.
4. **Telegram is the only network dependency** → durable outbox with retry + dedup.
5. **1366×768 resolution** → UI layout designed for it; no fixed heights that overflow.
6. **Financial correctness** → Decimal arithmetic end-to-end, backend-only money math,
   immutable transaction history, reversals instead of deletes.
7. **Uzbek (Latin) primary language** → all UI strings Uzbek; i18n structure ready for Russian/English.
8. **KGS currency** → 2-decimal Decimal, display format `1 234,56 сўм`-style (to be defined in design system).
9. **Single-machine deployment** → no installer auto-update needed in v1; data in stable app-data dir.

## 10. Risk Register (initial)

| ID | Risk | Severity | Mitigation |
|---|---|---|---|
| R1 | Windows packaging path unproven (macOS dev → Windows CI) | High | Set up CI packaging early (Phase 9 pre-check in Phase 3); verify sidecar protocol on Windows runner |
| R2 | Printer model/connection unknown | Medium | Queue-based RAW printing abstracts device; on-site verification in Phase 9; fallback: 80mm ESC/POS generic profile |
| R3 | WebView2 missing on target | Medium | Installer boots WebView2 bootstrapper |
| R4 | Unsigned exe triggers SmartScreen | Low | Single-device deployment; instructions to owner; optional self-signed cert later |
| R5 | Sidecar process lifecycle (crash/restart) | Medium | Tauri manages process: supervised spawn, health check, graceful shutdown on app exit, crash auto-restart |
| R6 | Data loss (SQLite) | High | WAL mode, FK enforcement, transactional checkout, scheduled `VACUUM INTO` backups + restore test in CI |
| R7 | Offline Telegram messages lost | Medium | SQLite outbox, idempotency keys, retry with backoff, delivery log |
| R8 | Clock skew on old PC | Low | NTP sync when online; business dates from local clock with audit |

## 11. Recommendations for Phase 1

1. **Stack (confirmed):** Tauri 2 + React + TypeScript + Vite (desktop); FastAPI + SQLAlchemy 2 +
   Alembic + Pydantic v2 + aiogram 3 (backend sidecar); SQLite (WAL, FK on); uvicorn bound to `127.0.0.1` only.
2. **Repository layout:** monorepo — `backend/` (Python), `desktop/` (Tauri+React), `docs/`, `scripts/`, CI workflows.
3. **Packaging strategy:** GitHub Actions `windows-latest` builds the PyInstaller onedir sidecar and the NSIS installer; artifacts stored as releases. Local macOS dev runs the same backend code natively via `uvicorn`.
4. **Data directory (Windows):** `%LOCALAPPDATA%\CafePOS\` (single-user machine; survives reinstalls; no admin needed at runtime). Final decision in Phase 1.
5. **Money:** Python `Decimal` with 2 places; amounts stored as integer minor units or NUMERIC strings in SQLite (decide in Phase 1 — recommended: INTEGER minor units for exactness, or DECIMAL-as-text with checks; schema doc will specify).
6. **Time:** store ISO-8601 local timestamps with UTC+6 offset; business date = local date of the cash shift.
7. **Testing:** pytest for backend (unit/integration/API), Vitest + React Testing Library for UI, Playwright (optional, later) for critical workflows; CI runs all tests on every push.
8. **Design system first (Phase 2):** define tokens (colors, spacing, typography), build the component library, then screens. Dark charcoal sidebar + warm orange accent + light workspace per spec.

## 12. Phase 0 Exit Criteria

- [x] Repository inspected (empty → greenfield)
- [x] Development environment inspected (macOS ARM, all toolchains present)
- [x] Windows target requirements documented (§4)
- [x] Tauri prerequisites verified (§5)
- [x] Python/Node versions verified (§6)
- [x] Printer connection type: identified as OPEN QUESTION with recommended handling (§7)
- [x] Assumptions and constraints documented (§8, §9)
- [x] Risk register created (§10)
- [x] Git repository initialized
- [x] Tracking files created (PROJECT_STATUS.md, DECISIONS.md, TASKS.md, CHANGELOG.md, OPEN_QUESTIONS.md)

**No code was written in Phase 0, as required.**

---

## STOP — AWAITING APPROVAL

Phase 1 (Architecture) will begin after review of this report. Questions for the
reviewer are collected in `OPEN_QUESTIONS.md` — the printer connection type is the
only item that may need input from the cafe owner before finalizing Phase 9 plans
(it does **not** block Phases 1–8).
