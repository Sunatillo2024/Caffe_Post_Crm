# CafePOS — Windows printer integration

> Status date: 2026-12-03. This document is the release evidence for the
> printer acceptance criterion. It distinguishes what was implemented and
> verified from what could not be verified on this machine.

## 1. Audit of the existing implementation (before changes)

| Question | Finding |
|---|---|
| Printing implemented? | Yes — `backend/app/services/print_service.py`, `api/v1/printing.py` |
| Print button in POS? | Yes — checkout receipt modal, receipt preview page |
| Print preview? | Yes — `desktop/src/components/ReceiptPaper.tsx` (HTML preview of the real receipt payload) |
| Receipt template? | Yes — ESC/POS text body built server-side from the stored receipt, not recalculated |
| 58 / 80 mm? | Yes — `width_mm` setting; 32 / 48 printable characters |
| Method | ESC/POS raw bytes sent to the Windows spooler through `win32print` (pywin32, RAW mode) |
| Printer configuration? | Partial — free-text queue name, width, copies, enabled, auto-print |
| Select installed printer? | **No** — user had to type the Windows queue name by hand |
| Offline? | Yes — no network calls in the print path; jobs go to the local spooler |

Existing safeguards kept: durable job files + manifest, retry endpoint, printing
is a separate side effect from payment (a failed print never fails or duplicates
a payment), auto-print is best-effort.

## 2. What was added

### Backend
- `GET /print/printers` — installed printer queues with default/current flags.
  - Windows: `win32print.EnumPrinters(LOCAL | CONNECTIONS)` and
    `GetDefaultPrinter`; spooler status bits are reported in Russian
    (`готов`, `нет бумаги`, `принтер отключён`, …).
  - macOS/Linux development: CUPS `lpstat -e` / `lpstat -d` so the settings UI
    can be exercised without Windows.
- `print_service._ru_printer_error` — Windows spooler errors (1801 unknown
  printer, 1803 invalid name, 1722 spooler down, 5 access denied, 31 offline,
  paper out) are returned as actionable Russian messages. A failed job is
  always `status = "failed"` with the reason; it is never reported as printed.
- Pre-flight checks in `_send_raw`: no printer selected, offline, no paper.
- Receipt body: added `Заказ №`, currency suffix `сом` on the total, and fixed
  word wrapping so a product name longer than the paper width is split instead
  of truncated. Refund slips and the 58/80 mm paths are unchanged.
- Test slip now prints a Cyrillic pangram and an amount in `сом`, so encoding
  and width are visible on paper.

### Frontend
- `Настройки → Принтер` now has a real select populated from installed
  printers, a **Обновить список** button, and the currently selected printer.
- Copies select 1–5; paper width 58/80; auto-print toggle; persistent save.
- **Тест печати** saves the form first, then prints with exactly that printer,
  and shows `напечатано` / `задание сформировано` / `ошибка + причина`.
- **Последние задания печати** table shows status and error per job, with a
  **Повторить** action for `failed`/`pending` jobs.
- Checkout and the receipt page no longer show a success toast when the job
  failed or is still pending.

## 3. Connection types

| Type | Status |
|---|---|
| USB thermal printer installed in Windows (ESC/POS) | Supported via the Windows spooler RAW path |
| Network thermal printer installed in Windows (ESC/POS) | Supported the same way through its queue |
| Windows-installed printer with a driver | Supported only if it accepts ESC/POS raw data; plain GDI-only printers are not covered by the raw path |
| Bluetooth | **Not claimed** — untested |
| 58 mm / 80 mm paper | Supported and covered by tests at the byte-layout level |
| Cyrillic | CP866 code page selected in the ESC/POS init; Cyrillic test slip added |

## 4. Test matrix and actual results

Run on macOS (development machine); no Windows host and no physical printer.

| Test | Result |
|---|---|
| Backend suite (139 tests) | Passed |
| Ruff | Clean |
| Printer discovery endpoint (POSIX branch) | Passed — returns platform, printers, default, selected, message |
| Saved printer/width/copies persist and are read back | Passed (API test) |
| Receipt contains order number, table, payment method, `сом`, Cyrillic | Passed (byte-level test) |
| Long product name wrapped, max 48 chars at 80 mm | Passed |
| 58 mm layout max 32 chars | Passed |
| Failed print status and Russian reason | Covered by unit path; Windows-specific branch not executable here |
| `tsc` / production build | Passed |
| Windows printer detection (`EnumPrinters`) | **Not performed** — requires Windows |
| Physical test receipt on 58/80 mm paper | **Not performed** — no printer |
| Cyrillic on physical printer | **Not performed** — no printer |
| Settings persist across app restart on Windows | **Not performed** — no Windows build |
| Windows installer end-to-end | **Not performed** — no Windows shell/installer in this repository |

## 5. Windows install/usage path (as designed)

1. Connect the receipt printer; install its Windows driver (not bundled).
2. Start CafePOS.
3. Open `Настройки → Принтер`, press **Обновить список**.
4. Select the queue, choose 58/80 mm, copies, auto-print; **Сохранить**.
5. Press **Тест печати** and confirm the Cyrillic test slip.
6. Customer receipts print from checkout (and automatically after payment when
   auto-print is on) without internet.

If no printer appears: the page shows a Russian message asking to connect the
printer and install its Windows driver. If the driver is missing, Windows does
not expose a queue, so CafePOS cannot select it — this is the expected
diagnostic.

## 6. Remaining limitations

- There is still **no Windows desktop shell or installer** in this repository
  (no Tauri/Electron crate), so no `.exe` was produced or tested.
- `pywin32` is declared in `backend/requirements.txt` for Windows
  (`pywin32>=306; sys_platform == "win32"`). A packaged sidecar must bundle it
  (PyInstaller hidden imports); no packaging configuration exists yet.
- The raw ESC/POS path assumes an ESC/POS-compatible printer. A Windows
  GDI-only printer would need a separate driver-rendering path.
- Printer status is read at send time; continuous paper/cover monitoring is not
  implemented.
- Bluetooth is untested and not advertised.
