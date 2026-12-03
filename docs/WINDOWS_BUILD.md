# CafePOS — Windows desktop build & installer

> Status date: 2026-12-03. A complete Tauri 2 + PyInstaller + NSIS build
> configuration now exists in the repository. **No `CafePOS-Setup.exe` was
> produced in this environment** because the build host is macOS; Tauri/NSIS
> Windows targets cannot be cross-compiled reliably from macOS. The exact
> Windows commands and a CI job are provided below, along with everything that
> *was* verified here.

## 1. Architecture implemented

```
CafePOS (Tauri 2, Rust)
├── WebView2 / WKWebView
│   └── React + Vite bundle (desktop/dist)
└── PyInstaller onedir sidecar (cafepos-backend)
    ├── FastAPI + Uvicorn on 127.0.0.1:<random port>
    ├── SQLite (WAL) in %APPDATA%\CafePOS
    ├── Alembic migrations on every launch
    └── ESC/POS + win32print
```

- The shell generates a 32-byte random launch token, sets
  `CAFEPOS_DATA_DIR`, `CAFEPOS_LOG_DIR`, `CAFEPOS_API_TOKEN=…`,
  `CAFEPOS_PORT=0`, and spawns the sidecar with no console window
  (`CREATE_NO_WINDOW` on Windows).
- The sidecar prints `{"event":"ready","port":…}` on stdout; the shell then
  polls `GET /api/v1/health` with the token for up to 25 s.
- The frontend receives port + token through the Tauri command `backend_info`
  and talks directly to `http://127.0.0.1:<port>/api/v1`. A plain browser
  (Vite dev/tests) still uses the `/api` proxy and `dev-token`.
- On exit the shell calls `POST /api/v1/shutdown`; Uvicorn stops, closes
  SQLite/WAL and exits 0. The shell force-kills after a 5 s grace period.
- `tauri-plugin-single-instance` focuses the existing window on a second launch.
- The API binds loopback only; it is never exposed to the network.

## 2. Data locations

| Path | Content |
|---|---|
| `%APPDATA%\CafePOS\cafepos.db` | SQLite database (WAL/SHM alongside) |
| `%APPDATA%\CafePOS\backups\` | Scheduled and pre-migration backups |
| `%APPDATA%\CafePOS\images\products\` | Product photos |
| `%APPDATA%\CafePOS\print_queue\` | Durable ESC/POS jobs |
| `%APPDATA%\CafePOS\logs\sidecar.log` | Sidecar stderr/log lines |
| `%ProgramFiles%\CafePOS\` (per-machine NSIS) | Read-only app binaries + bundled sidecar |

The installer never writes to or deletes `%APPDATA%\CafePOS`; upgrades reuse
the existing database, and uninstalling leaves user data in place. Restoring a
backup is available inside `Настройки → Резервные копии`.

## 3. Windows prerequisites (build machine)

- Windows 10/11 x64
- Python 3.11 x64
- Node.js 20+ and npm
- Rust stable MSVC toolchain (`rustup default stable-msvc`)
- Visual Studio Build Tools with **Desktop development with C++**
- WebView2 runtime (present on Windows 10/11; the installer embeds the offline
  bootstrapper)

## 4. Build commands (Windows)

From the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-sidecar.ps1
powershell -ExecutionPolicy Bypass -File scripts\build-windows.ps1
```

Or step by step:

```powershell
cd backend
python -m pip install -r requirements.txt
python -m PyInstaller cafepos-backend.spec --noconfirm

cd ..\desktop
New-Item -ItemType Directory -Force src-tauri\binaries | Out-Null
Copy-Item -Recurse -Force ..\backend\dist\cafepos-backend src-tauri\binaries\cafepos-backend
npm ci
npm run tauri build
```

Output:

```
desktop\src-tauri\target\release\bundle\nsis\CafePOS_0.4.1_x64-setup.exe
```

`scripts\build-windows.ps1` copies it to `CafePOS-Setup.exe` in the repo root.
A GitHub Actions workflow (`.github/workflows/windows-package.yml`) builds the
same artifact on `windows-latest` and uploads `CafePOS-Setup` for
`workflow_dispatch` or `v*` tags.

## 5. Installer behaviour (NSIS)

- Per-machine install into `Program Files\CafePOS` (UAC prompt).
- Desktop and Start Menu shortcuts, uninstall entry in Apps & Features.
- WebView2 **offline installer** is embedded, so installation does not require
  internet (installer is correspondingly large).
- Clean install and upgrade both keep `%APPDATA%\CafePOS` untouched.
- Uninstall removes application files only; the database, images and backups
  remain. There is no silent data deletion.

## 6. Verification performed on this macOS host

| Check | Result |
|---|---|
| `cargo check` for the Tauri crate | Passed (Tauri 2.13, Rust 1.99) |
| Tauri dev shell launch + WebView | Passed — WebView connected to Vite, window process running |
| Tauri production build (`npx tauri build --no-bundle`) | Passed — release binary built (Rust 1.99, Tauri 2.13) |
| Production shell launch with resource-layout sidecar | Passed — release binary resolved `cafepos-backend` from the staged resource directory, spawned it, waited for health |
| Sidecar auto-spawn from the shell | Passed — `python -m app.main` child with injected env (dev) and packaged binary (release) |
| Handshake + `/health` wait | Passed — shell exposed port after health |
| AppData layout | Passed — DB, WAL, `backups/`, `images/products/`, `print_queue/`, `logs/sidecar.log` created under the test data dir |
| Automatic migrations on first launch | Passed — all migrations to `h8d1e2f3a4b5` |
| Packaged PyInstaller sidecar (macOS arm64) | Passed — handshake, health, DB, `integrity_check=ok` |
| Graceful shutdown endpoint | Passed — packaged sidecar exits 0 after `POST /shutdown` |
| Shell window-close → shutdown hook | Not automated on macOS; the hook is wired to `RunEvent::ExitRequested`, the endpoint it calls was verified above. Windows checklist step 5 covers it end-to-end. |
| Restart persistence (packaged sidecar, same data dir) | Passed — schema unchanged, data present, no re-migration |
| Frontend `tsc` + production build | Passed |
| Windows `.exe` / NSIS build | **Not performed — macOS host** |
| Install/uninstall on Windows | **Not performed** |
| Windows printer enumeration / physical print | **Not performed** (see `docs/WINDOWS_PRINTER.md`) |
| Offline-start test on Windows | **Not performed** |

## 7. What still must be verified on Windows

1. `scripts\build-windows.ps1` produces `CafePOS-Setup.exe`.
2. Install on clean Windows 10 and Windows 11; launch from the Desktop shortcut.
3. Confirm the window opens at 1366×768 with no address bar/devtools.
4. Log in, create an order, pay, print a receipt on a real printer.
5. Close the app; confirm `cafepos-backend.exe` exits (Task Manager) and no
   console window remains.
6. Relaunch; confirm data persisted and no duplicate migration/backup spam.
7. Disconnect the network and repeat login/order/payment/report/backup.
8. Upgrade-install over the previous version; confirm the database is intact.
9. Uninstall; confirm `%APPDATA%\CafePOS` still contains the database.

## 8. Known limitations

- No Windows build was executed here, so the final `.exe` is unverified; the
  release shell was validated on macOS with the packaged onedir sidecar.
- The installer is unsigned. Windows SmartScreen will warn until a code-signing
  certificate is configured (`bundle.windows.certificateThumbprint`/
  `signCommand`).
- The offline WebView2 bootstrapper makes the installer large.
- There is no auto-updater and no automatic sidecar restart after a crash (the
  app must be restarted; SQLite WAL keeps data safe).
- GDI-only printers and Bluetooth are not supported (ESC/POS through the
  Windows spooler only).
- Product images and backups are stored in AppData but are not part of a single
  atomic database backup artifact.
