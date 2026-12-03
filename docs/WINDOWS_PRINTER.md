# CafePOS — XP-58C thermal printer (58 mm)

> Status date: 2026-12-03. This page describes the two supported print paths,
> what was verified automatically, and what still needs a physical Windows PC.

## 1. Why there are two print paths

The backend (FastAPI + SQLite) is a separate process from the browser UI.

| Setup | Where the backend runs | Who can reach the XP-58C |
|---|---|---|
| **Wi-Fi test** (today) | MacBook; Windows PC opens the UI over the network | Only the Windows PC — the Mac has no route to the Windows spooler |
| **Windows desktop build** (later) | Inside the Windows app, on the same PC | Both the browser and the backend (local spooler) |

So the printer setting has a **transport**:

- `browser` (**default**) — the workstation that is actually looking at the
  screen renders a 58 mm slip and opens its own print dialog. The Windows
  driver prints to the XP-58C. Works over Wi-Fi, works without internet.
  Copies are chosen in the print dialog, so pressing Print once = one job.
- `native` — the backend writes ESC/POS bytes straight into the Windows
  spooler (`win32print`, RAW, pywin32). Only meaningful when the backend runs on
  the Windows machine. Keeps the existing durable job queue, retry and
  auto-print-after-payment.

`Настройки → Принтер → Способ печати` switches between them. Auto-print exists
only for `native`; in `browser` mode the backend deliberately does **not** spool
anything, which is what prevents a duplicate receipt (one from the browser, one
from the server).

## 2. Existing implementation (unchanged, kept)

- `backend/app/services/print_service.py` — ESC/POS body, CP866 code page,
  32 characters at 58 mm / 48 at 80 mm, word wrapping, refund and test slips,
  durable `print_queue/*.bin` + `*.json` manifest, retry, spooler errors in
  Russian, pre-flight offline / no-paper checks.
- `backend/app/api/v1/printing.py` — `/print/printers`, `/print/receipts/{n}`,
  `/print/refunds/{id}`, `/print/test`, `/print/jobs`, retry.
- `desktop/src/pages/AppSettings.tsx` — printer picker, width, copies, test
  print, last jobs with retry.
- `desktop/src/components/ReceiptPaper.tsx` — on-screen receipt preview.

Printing is still a read-only side effect: it never changes an order, payment
or shift, and a printer failure never fails a sale.

## 3. What was added for the Wi-Fi setup

- `desktop/src/lib/print.ts` — browser slip renderer:
  - same line layout as the ESC/POS body (centered header, `=`/`-` rules,
    right-aligned amounts, wrapped long product names);
  - printable width **48 mm for 58 mm paper** (72 mm for 80 mm), monospace
    2.5 mm so exactly 32 / 48 characters fit a line;
  - `printSlip()` injects one `#cafepos-print-root` element and calls
    `window.print()` **once**, so a press is one job; `@media print` hides the
    app UI and `@page { margin: 0 }` removes browser margins;
  - test slip with Cyrillic, width and an amount in `сом`.
- `desktop/src/lib/usePrinter.ts` — transport, paper width and receipt footer.
- `Checkout` and `ReceiptPreview` print through the configured transport; the
  browser path prints the already-loaded receipt payload (no extra API calls
  that could be mistaken for a re-sale).
- `AppSettings` — transport selector, width hint, and a **Тест печати** button
  that opens the browser dialog in `browser` mode and uses the ESC/POS job in
  `native` mode.
- Backend: `printer.transport` setting (`browser` | `native`, default
  `browser`), validated like every other setting; `maybe_auto_print` skips
  non-native transports. `settings_service.get_section` now merges stored
  values over `DEFAULTS`, so an existing config without `transport` reads the
  new default instead of raising `KeyError`.

### Universal Windows printer discovery

- `print_service._windows_printers()` enumerates **every installed spooler
  queue** with `EnumPrinters(PRINTER_ENUM_LOCAL | PRINTER_ENUM_CONNECTIONS)`
  and reads the default queue with `GetDefaultPrinter()`. Nothing is
  hardcoded: no `LPT1`, `COM1` or `USB001` anywhere in the code — the user
  picks a printer **by name**, and the Windows driver owns the port.
- The list (`GET /print/printers`) returns name, default flag, status
  (`готов` / `нет бумаги` / `принтер отключён` …) and the saved selection, so
  the Settings picker shows real queues, including network printers added to
  that Windows machine.
- `print_service.resolve_printer()` chooses the queue:
  - a saved `queue_name` is used when it still exists;
  - an **empty** selection falls back to the Windows default printer, so a
    fresh install prints without configuration;
  - an explicitly saved queue that disappeared returns
    `Принтер «…» не найден в Windows — обновите список и выберите принтер заново`;
  - no queue at all returns a message asking for a USB connection + driver.
- The resolved name is stored in the job manifest, so `retry` resends to the
  queue that actually received the job and the jobs table shows it.
- `Тест печати` always attempts a real send in `native` mode, even when the
  auto-print switch is off: the operator explicitly asked for paper, and
  misconfiguration comes back as the message above instead of a silent
  `rendered` job.

## 4. Windows setup for the XP-58C (Wi-Fi test)

1. Install the XP-58C Windows driver (USB or network port) and print the
   Windows test page — this proves the driver, port and paper width.
2. In Windows, set the printer as default (or remember its name).
3. On the Windows PC open CafePOS in Chrome/Edge and log in.
4. `Настройки → Принтер`:
   - Способ печати → **Браузер этого компьютера**
   - Ширина бумаги → **58 мм**
   - **Сохранить**, then **Тест печати**.
5. In the print dialog pick the XP-58C, paper 58 mm, margins **None**,
   scale **100 %** (no "fit to page").
6. Pay a test order and press **Печать**: the slip must appear once.

Chrome remembers the chosen printer per origin, so later receipts go to the
XP-58C with one click. If the dialog prints blank paper, the wrong printer or
"Save as PDF" was selected — the slip above is plain text and needs no font
packages.

## 5. Windows desktop build (later, no MacBook in the loop)

The Tauri 2 shell (`desktop/src-tauri`) already runs the sidecar on the same
Windows machine, so `native` becomes available:

1. Install the XP-58C driver on that PC.
2. `Настройки → Принтер` → Способ печати **ESC/POS с сервера (Windows-приложение)**.
3. **Обновить список**, then either leave the selection on
   **Принтер по умолчанию** (the Windows default queue) or pick a specific
   queue; set 58 mm, copies, enable the printer, optionally auto-print,
   **Сохранить**, **Тест печати**.
4. `pywin32` must be bundled by the sidecar build (`backend/requirements.txt`
   pins it for `win32`; PyInstaller hidden imports must include it).

Nothing in the browser path depends on the MacBook: the Mac only serves the UI
and the API, and the slip is rendered on the Windows workstation.

## 6. Test evidence

### Automated (this repository, macOS)

| Check | Result |
|---|---|
| `pytest` (backend, whole suite) | **149 passed** (10 new: transport default/edit/reject, auto-print silent in `browser`, exactly one job in `native`; plus 7 simulated-spooler tests: list + default flag, default fallback, explicit selection wins, missing queue message, no printers message, no default message, no-paper status) |
| `ruff check app tests` | Clean |
| `vitest` (frontend) | **53 passed** (9 new in `print.test.ts`: 32-char limit, word wrap without loss, stored figures, 80 mm = 48 chars, `ИТОГО` alignment, test slip, transport default, single `print()` call per press, HTML escaping) |
| `tsc --noEmit` | Clean |
| `npm run build` | Built |
| Slip render at 58 mm (real module, headless Chrome, print media) | 48 mm wide box, every line ≤ 32 chars, PDF single page 58 mm |

The slip render is **simulated**: it proves the HTML/CSS layout and character
widths, not ink on paper.

### Not performed here (no Windows host, no printer)

- Physical print on the XP-58C (USB or network port) — **not tested**.
- Cyrillic legibility on paper — **not tested** (browser uses system fonts, so
  no CP866 limitation applies; the ESC/POS path still uses CP866).
- Windows print dialog defaults / remembered printer — **not tested**.
- ESC/POS `native` path on a real Windows queue — **not tested** physically.
  The spooler logic (enumeration, default fallback, missing queue, no-paper)
  is covered by **simulated** pywin32 tests only; no Windows host ran them.
- Duplicate check on paper — **not tested**; duplicates are prevented by
  design (backend skips auto-print unless `native`, and the browser path calls
  `window.print()` once per press), and covered by the tests above.

## 7. Known limitations

- Browser printing shows the OS print dialog; it cannot be fully silent. For
  hands-free auto-print use the Windows desktop build with `native`.
- The `browser` path needs a real browser (Chrome/Edge). Whether the Tauri
  WebView2 window shows a print dialog on a given Windows version must be
  checked before making `browser` the desktop default — the recommended
  desktop setting is `native`.
- 58 mm slips are deliberately plain text: no logo, no barcode. Adding a logo
  means rasterizing an image for ESC/POS and a `<img>` for the browser path.
