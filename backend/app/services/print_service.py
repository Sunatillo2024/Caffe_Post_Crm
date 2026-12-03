"""ESC/POS receipt printing with a durable queue (master prompt §6, D-039).

Printing is a read-only side effect: rendering never writes to orders or
payments, and a printer failure never fails a payment. Each job is written to
``<data_dir>/print_queue`` as raw bytes plus a JSON manifest, so a job survives
a restart and can be retried. On Windows the bytes are sent to the printer's
RAW spooler via pywin32; on other platforms the job is only rendered, which is
what the test suite and macOS development use.
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
import sys
import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
from app.core import tenant
from app.core.errors import NotFoundError
from app.models.payments import Refund
from app.schemas.schemas import (
    PrinterInfoOut,
    PrinterListOut,
    PrintJobOut,
    ReceiptOut,
    RefundOut,
)
from app.services import order_service, refund_service, settings_service

log = logging.getLogger("cafepos.print")

_ESC = b"\x1b"
_INIT = _ESC + b"@" + _ESC + b"t" + bytes([17])  # ESC @ + code page CP866
_ALIGN_LEFT = _ESC + b"a\x00"
_ALIGN_CENTER = _ESC + b"a\x01"
_BOLD_ON = _ESC + b"E\x01"
_BOLD_OFF = _ESC + b"E\x00"
_DOUBLE = b"\x1d!" + bytes([0x11])
_NORMAL = b"\x1d!" + bytes([0x00])
_CUT = b"\n\n\n" + b"\x1dV\x42\x00"

_CHARS = {58: 32, 80: 48}
_JOB_ID = re.compile(r"^[A-Za-z0-9._-]{1,80}$")


def paper_chars(width_mm: int) -> int:
    return _CHARS.get(width_mm, 48)


def _money(minor: int, *, currency: bool = False) -> str:
    sign = "−" if minor < 0 else ""
    minor = abs(int(minor))
    whole, frac = divmod(minor, 100)
    whole_str = f"{whole:,}".replace(",", " ")
    value = f"{sign}{whole_str},{frac:02d}"
    return f"{value} сом" if currency else value


def _qty(qty_milli: int) -> str:
    return f"{qty_milli / 1000:.3f}".rstrip("0").rstrip(".")


def _rule(width: int) -> str:
    return "-" * width


def _row(left: str, right: str, width: int) -> str:
    """Left text + right-aligned amount on one width-limited line."""
    left = left[: max(0, width - len(right) - 1)]
    return left + " " * max(1, width - len(left) - len(right)) + right


def _wrap(text: str, width: int) -> list[str]:
    """Wrap text without dropping characters of a word longer than the line."""
    if width < 1:
        return [text]
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        while len(word) > width:
            if current:
                lines.append(current)
                current = ""
            lines.append(word[:width])
            word = word[width:]
        candidate = f"{current} {word}".strip()
        if len(candidate) <= width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def _center(text: str, width: int) -> str:
    return text.center(width)


def _center_lines(text: str, width: int) -> list[str]:
    return [_center(line, width) for line in _wrap(text, width)]


def _receipt_body(receipt: ReceiptOut, footer: str, width: int) -> str:
    lines: list[str] = []
    lines.append(_center(receipt.cafe_name, width))
    if receipt.cafe_address:
        lines.append(_center(receipt.cafe_address, width))
    if receipt.cafe_phone:
        lines.append(_center(receipt.cafe_phone, width))
    lines.append("=" * width)
    lines.append(f"ЧЕК №{receipt.receipt_number}")
    lines.append(f"Заказ №{receipt.order_id}")
    lines.append(f"Дата: {receipt.created_at[:16].replace('T', ' ')}")
    lines.append(f"Кассир: {receipt.cashier}")
    if receipt.table_number is not None:
        lines.append(f"Стол: {receipt.table_number}")
    lines.append(_rule(width))
    for item in receipt.items:
        lines.extend(_wrap(item.name, width))
        lines.append(
            _row(
                f"  {_qty(item.qty_milli)} x {_money(item.unit_price_minor)}",
                _money(item.line_total_minor),
                width,
            )
        )
    lines.append(_rule(width))
    if receipt.discount_minor:
        lines.append(_row("Подытог", _money(receipt.subtotal_minor), width))
        lines.append(_row("Скидка", "-" + _money(receipt.discount_minor), width))
    lines.append(_row("ИТОГО", _money(receipt.total_minor, currency=True), width))
    for payment in receipt.payments:
        lines.append(_row(payment.method_name, _money(payment.amount_minor), width))
    if receipt.change_minor:
        lines.append(_row("Сдача", _money(receipt.change_minor), width))
    lines.append("=" * width)
    if footer:
        for line in _wrap(footer, width):
            lines.append(_center(line, width))
    lines.append(_center("Спасибо за визит!", width))
    return "\n".join(lines)


def _refund_body(refund: RefundOut, cafe: dict, width: int) -> str:
    lines: list[str] = []
    lines.append(_center(str(cafe.get("name") or "CafePOS"), width))
    lines.append("=" * width)
    lines.append("ВОЗВРАТ")
    if refund.receipt_number is not None:
        lines.append(f"Документ №{refund.receipt_number}")
    lines.append(f"Заказ: #{refund.order_id}")
    lines.append(f"Дата: {refund.created_at[:16].replace('T', ' ')}")
    lines.append(f"Кассир: {refund.created_by or '—'}")
    lines.append(_rule(width))
    lines.extend(_wrap(f"Причина: {refund.reason}", width))
    lines.append(_rule(width))
    for item in refund.items:
        lines.extend(_wrap(item.name, width))
        lines.append(
            _row(f"  {_qty(item.qty_milli)}", _money(item.amount_minor), width)
        )
    lines.append(_rule(width))
    lines.append(_row("ИТОГО ВОЗВРАТ", _money(refund.total_minor), width))
    lines.append("=" * width)
    lines.append(_center("Возврат оформлен", width))
    return "\n".join(lines)


def _encode(text: str, width_mm: int) -> bytes:
    # CP866 is selected by _INIT; unknown characters degrade to `?` instead of
    # breaking the job.
    body = text.encode("cp866", errors="replace")
    return _INIT + _ALIGN_LEFT + _NORMAL + body + _ALIGN_CENTER + _CUT


# Windows spooler status bits exposed by EnumPrinters(level 2) and GetPrinter.
_WIN_STATUS = {
    0x00000001: "приостановлен",
    0x00000002: "ошибка принтера",
    0x00000008: "замятие бумаги",
    0x00000010: "нет бумаги",
    0x00000020: "принтер отключён",
    0x00000040: "требуется ручная подача",
    0x00000080: "нет связи с принтером",
    0x00000800: "переполнен выходной лоток",
    0x00001000: "принтер недоступен",
    0x00400000: "нет тонера/чернил",
}
_WIN_BUSY = 0x00000200 | 0x00000400 | 0x00004000 | 0x00008000


def _windows_status_text(status: int) -> str:
    problems = [label for bit, label in _WIN_STATUS.items() if status & bit]
    if problems:
        return ", ".join(problems)
    if status & _WIN_BUSY:
        return "печать"
    return "готов"


def _ru_printer_error(exc: BaseException) -> str:
    """Translate common Windows spooler failures into an actionable Russian text."""
    code = exc.args[0] if exc.args and isinstance(exc.args[0], int) else None
    known = {
        5: "Нет доступа к принтеру — проверьте права пользователя Windows",
        31: "Принтер выключен или недоступен",
        1722: "Служба печати Windows (Print Spooler) не отвечает — перезапустите её",
        1801: "Принтер не найден в Windows — выберите его заново в настройках",
        1803: "Неверное имя принтера — обновите список и выберите принтер",
        1804: "Драйвер принтера не найден — установите драйвер Windows",
        3003: "Принтер не может принять задание — проверьте подключение и бумагу",
    }
    text = known.get(code) if code is not None else None
    if text is None:
        text = "Не удалось отправить задание на печать"
    detail = str(exc).strip()
    return f"{text} ({detail})" if detail else text


def _enum_windows_names(win32print) -> list[str]:
    """Every queue the Windows spooler knows: local USB/serial and connected.

    Ports are deliberately never named here: the user picks a printer by its
    spooler name (e.g. "XP-58C") and the driver decides the real port.
    """
    flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
    names: list[str] = []
    for row in win32print.EnumPrinters(flags, None, 2):
        name = row.get("pPrinterName") if isinstance(row, dict) else row[2]
        if name and str(name) not in names:
            names.append(str(name))
    return names


def resolve_printer(configured: str) -> tuple[str | None, str | None]:
    """Pick the queue to print on. Returns ``(name, error)``.

    An empty ``configured`` name means "Windows default printer", so a fresh
    install prints without any setup and the cashier can still pin one queue
    explicitly. Outside Windows the configured name is passed through: the job
    is only rendered there, never spooled.
    """
    if sys.platform != "win32":
        return (configured or None, None)
    try:
        import win32print  # type: ignore[import-not-found]
    except ImportError:  # pragma: no cover - Windows-only dependency
        return None, "Не установлен pywin32 — печать Windows недоступна"
    try:
        installed = _enum_windows_names(win32print)
    except Exception as exc:  # noqa: BLE001 - spooler error must not break settings
        return None, _ru_printer_error(exc)
    if not installed:
        return None, (
            "Принтер не найден в Windows. Подключите принтер по USB, установите "
            "драйвер и нажмите «Обновить список»."
        )
    if configured:
        if configured in installed:
            return configured, None
        return None, (
            f"Принтер «{configured}» не найден в Windows — обновите список "
            "и выберите принтер заново"
        )
    try:
        default = win32print.GetDefaultPrinter()
    except Exception:  # noqa: BLE001 - no default printer is a normal state
        default = None
    if default:
        return str(default), None
    return None, (
        "Принтер не выбран, и в Windows нет принтера по умолчанию — "
        "выберите принтер в Настройки → Принтер"
    )


def _send_raw(printer: str, data: bytes) -> tuple[bool, str, str | None, str]:
    """Send ESC/POS bytes to a Windows spooler queue.

    Returns ``(ok, status, error, printer_used)`` where ``printer_used`` is the
    resolved queue name (the Windows default when none was configured).
    """
    if sys.platform != "win32":
        # Development/test on macOS or Linux: the job is rendered and queued,
        # but raw Windows spooling cannot be exercised there.
        return (
            False,
            "rendered",
            "Задание сформировано (отправка в Windows-очередь доступна только на Windows)",
            printer,
        )
    resolved, error = resolve_printer(printer)
    if resolved is None:
        # A missing selection is fixable in settings (pending); a queue that was
        # explicitly chosen but vanished is a real failure the cashier must see.
        return False, ("failed" if printer else "pending"), error, printer
    try:
        import win32print  # type: ignore[import-not-found]
    except ImportError:  # pragma: no cover - Windows-only dependency
        return False, "pending", "Не установлен pywin32 — печать Windows недоступна", printer
    try:
        handle = win32print.OpenPrinter(resolved)
        try:
            info = win32print.GetPrinter(handle, 2)
            status_bits = int(info.get("Status", 0)) if isinstance(info, dict) else 0
            if status_bits & 0x00000020:
                return (
                    False,
                    "failed",
                    "Принтер отключён или выключен — проверьте кабель и питание",
                    resolved,
                )
            if status_bits & 0x00000010:
                return (
                    False,
                    "failed",
                    "В принтере нет бумаги — заправьте чековую ленту",
                    resolved,
                )
            win32print.StartDocPrinter(handle, 1, ("CafePOS receipt", None, "RAW"))
            try:
                win32print.StartPagePrinter(handle)
                win32print.WritePrinter(handle, data)
                win32print.EndPagePrinter(handle)
            finally:
                win32print.EndDocPrinter(handle)
        finally:
            win32print.ClosePrinter(handle)
        return True, "printed", None, resolved
    except Exception as exc:  # noqa: BLE001 - printer offline/driver error must not break the app
        return False, "failed", _ru_printer_error(exc), resolved


def _windows_printers() -> tuple[list[PrinterInfoOut], str | None, str | None]:
    try:
        import win32print  # type: ignore[import-not-found]
    except ImportError:  # pragma: no cover - Windows-only dependency
        return [], None, "Не установлен pywin32 — список принтеров Windows недоступен"
    try:
        rows = win32print.EnumPrinters(
            win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS, None, 2
        )
    except Exception as exc:  # noqa: BLE001 - never break settings on a spooler error
        return [], None, _ru_printer_error(exc)
    try:
        default = win32print.GetDefaultPrinter()
    except Exception:  # noqa: BLE001 - no default printer is a normal state
        default = None
    printers: list[PrinterInfoOut] = []
    for row in rows:
        name = row.get("pPrinterName") if isinstance(row, dict) else row[2]
        if not name or any(p.name == name for p in printers):
            continue
        status_bits = int(row.get("Status", 0)) if isinstance(row, dict) else 0
        printers.append(
            PrinterInfoOut(
                name=str(name),
                is_default=bool(default and name == default),
                status=_windows_status_text(status_bits),
            )
        )
    message = None if printers else (
        "Принтер не найден. Подключите принтер, установите драйвер Windows и обновите список."
    )
    return printers, default, message


def _posix_printers() -> tuple[list[PrinterInfoOut], str | None, str | None]:
    """Installed CUPS queues — used by developers/testers outside Windows."""
    try:
        listing = subprocess.run(
            ["lpstat", "-e"], capture_output=True, text=True, timeout=3, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return [], None, "Принтеры не найдены (Windows-обнаружение доступно только на Windows)"
    names = [line.strip() for line in listing.stdout.splitlines() if line.strip()]
    default = None
    try:
        found = subprocess.run(
            ["lpstat", "-d"], capture_output=True, text=True, timeout=3, check=False
        )
        if ":" in found.stdout:
            default = found.stdout.split(":", 1)[1].strip() or None
    except (OSError, subprocess.SubprocessError):
        default = None
    printers = [
        PrinterInfoOut(name=name, is_default=bool(default and name == default))
        for name in names
    ]
    message = (
        "Обнаружение принтеров Windows работает только на Windows; показаны принтеры этой системы."
        if printers
        else "Принтер не найден. Подключите принтер и установите драйвер, затем обновите список."
    )
    return printers, default, message


def list_printers(session: Session) -> PrinterListOut:
    if sys.platform == "win32":
        printers, default, message = _windows_printers()
    else:
        printers, default, message = _posix_printers()
    selected = str(_printer_config(session).get("queue_name") or "")
    for printer in printers:
        printer.is_current = printer.name == selected
    return PrinterListOut(
        platform=sys.platform,
        printers=printers,
        default=default,
        selected=selected,
        message=message,
    )


def _manifest_path(job_id: str) -> Path:
    if not _JOB_ID.match(job_id):
        raise NotFoundError("Печать")
    return settings.print_dir / f"{job_id}.json"


def _write_job(
    *,
    cafe_id: int,
    data: bytes,
    kind: str,
    receipt_number: int | None,
    order_id: int | None,
    width_mm: int,
    copies: int,
    printer: str,
    printer_enabled: bool,
) -> PrintJobOut:
    settings.print_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    job_id = f"{stamp}-{uuid.uuid4().hex[:8]}"
    payload = data * max(1, copies)
    (settings.print_dir / f"{job_id}.bin").write_bytes(payload)

    used_printer = printer
    if printer_enabled:
        _ok, status, error, used_printer = _send_raw(printer, payload)
    else:
        status, error = "rendered", "printer disabled in settings"

    manifest = {
        "id": job_id,
        "cafe_id": cafe_id,
        "kind": kind,
        "receipt_number": receipt_number,
        "order_id": order_id,
        "width_mm": width_mm,
        "copies": copies,
        "printer": used_printer,
        "status": status,
        "error": error,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    _manifest_path(job_id).write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    return PrintJobOut(**manifest)


def _printer_config(session: Session) -> dict:
    return settings_service.get_section(session, "printer")


def enqueue_receipt(session: Session, receipt_number: int) -> PrintJobOut:
    receipt = order_service.receipt_by_number(session, receipt_number)
    config = _printer_config(session)
    width_mm = int(config.get("width_mm", 80))
    footer = str(settings_service.get_section(session, "receipt").get("footer") or "")
    body = _receipt_body(receipt, footer, paper_chars(width_mm))
    return _write_job(
        cafe_id=tenant.cafe_id(session),
        data=_encode(body, width_mm),
        kind="receipt",
        receipt_number=receipt_number,
        order_id=receipt.order_id,
        width_mm=width_mm,
        copies=int(config.get("copies", 1)),
        printer=str(config.get("queue_name") or ""),
        printer_enabled=bool(config.get("enabled")),
    )


def enqueue_refund(session: Session, refund_id: int) -> PrintJobOut:
    refund = tenant.get_scoped(session, Refund, refund_id, "Возврат")
    config = _printer_config(session)
    width_mm = int(config.get("width_mm", 80))
    cafe = settings_service.get_section(session, "cafe")
    body = _refund_body(refund_service.refund_out(session, refund), cafe, paper_chars(width_mm))
    return _write_job(
        cafe_id=refund.cafe_id,
        data=_encode(body, width_mm),
        kind="refund",
        receipt_number=refund.receipt_number,
        order_id=refund.order_id,
        width_mm=width_mm,
        copies=int(config.get("copies", 1)),
        printer=str(config.get("queue_name") or ""),
        printer_enabled=bool(config.get("enabled")),
    )


def enqueue_test(session: Session) -> PrintJobOut:
    config = _printer_config(session)
    width_mm = int(config.get("width_mm", 80))
    cafe = settings_service.get_section(session, "cafe")
    width = paper_chars(width_mm)
    lines = [
        _center(str(cafe.get("name") or "CafePOS"), width),
        "=" * width,
        _center("ТЕСТОВАЯ ПЕЧАТЬ", width),
        _center(f"{width_mm} мм · {width} символов", width),
        _rule(width),
        _row("Проверка связи", "OK", width),
        *_center_lines("Кириллица: Съешь ещё этих мягких французских булок", width),
        _row("Сумма", _money(123450, currency=True), width),
        "=" * width,
    ]
    return _write_job(
        cafe_id=tenant.cafe_id(session),
        data=_encode("\n".join(lines), width_mm),
        kind="test",
        receipt_number=None,
        order_id=None,
        width_mm=width_mm,
        copies=1,
        printer=str(config.get("queue_name") or ""),
        # An explicit test print always goes to the printer: the cashier asked
        # for paper, so the enabled/auto-print switches must not silently
        # swallow it. Misconfiguration still comes back as a clear error.
        printer_enabled=True,
    )


def maybe_auto_print(session: Session, receipt_number: int) -> None:
    """Auto-print after payment; never let a printer problem affect the sale.

    Only the native transport auto-prints. With the browser transport the
    workstation's browser mints the receipt, so printing here as well would
    produce two copies of the same sale.
    """
    try:
        config = _printer_config(session)
        if config.get("transport", "browser") != "native":
            return
        if config.get("enabled") and config.get("auto_print"):
            enqueue_receipt(session, receipt_number)
    except Exception:  # printing is best-effort by design
        log.debug("auto-print skipped", exc_info=True)


def list_jobs(session: Session, limit: int = 100) -> list[PrintJobOut]:
    cafe_id = tenant.cafe_id(session)
    settings.print_dir.mkdir(parents=True, exist_ok=True)
    files = sorted(settings.print_dir.glob("*.json"), reverse=True)[: max(1, min(limit, 500))]
    jobs: list[PrintJobOut] = []
    for path in files:
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if data.get("cafe_id") != cafe_id:
            continue
        try:
            jobs.append(PrintJobOut(**data))
        except ValueError:
            continue
    return jobs


def retry_job(session: Session, job_id: str) -> PrintJobOut:
    path = _manifest_path(job_id)
    if not path.is_file():
        raise NotFoundError("Задание печати")
    manifest = json.loads(path.read_text())
    if manifest.get("cafe_id") != tenant.cafe_id(session):
        raise NotFoundError("Задание печати")
    binary = settings.print_dir / f"{job_id}.bin"
    if not binary.is_file():
        raise NotFoundError("Задание печати")
    _ok, status, error, used = _send_raw(
        str(manifest.get("printer") or ""), binary.read_bytes()
    )
    manifest.update({"status": status, "error": error, "printer": used})
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    return PrintJobOut(**manifest)
