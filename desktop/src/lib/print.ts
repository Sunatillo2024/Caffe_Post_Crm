// Browser receipt printing for 58 mm / 80 mm thermal paper.
//
// Why this exists: in the Wi-Fi setup the FastAPI backend runs on another
// machine (the MacBook), so its ESC/POS spooler cannot reach the Windows
// printer. The workstation's own browser can: it renders a monospace slip and
// opens the native print dialog, where the Windows driver for the XP-58C is
// already installed.
//
// The layout mirrors `backend/app/services/print_service.py` line for line
// (32 characters at 58 mm, 48 at 80 mm) so paper from both transports looks
// the same. Nothing here is money math: every figure comes from the stored
// receipt payload.

import { formatMoney } from "./format";
import { t } from "../i18n";
import type { Receipt } from "./api";

export type PrintTransport = "browser" | "native";

const PRINT_ROOT_ID = "cafepos-print-root";

/** Printable characters per line: 58 mm → 32, 80 mm → 48. */
export function paperChars(widthMm: number): number {
  return widthMm === 58 ? 32 : 48;
}

/** Paper width in CSS millimetres (48 / 72 mm printable area). */
export function paperWidthMm(widthMm: number): number {
  return widthMm === 58 ? 48 : 72;
}

export function transportOf(settings: Record<string, unknown> | undefined): PrintTransport {
  return settings?.transport === "native" ? "native" : "browser";
}

function money(minor: number, opts: { currency?: boolean; decimals?: boolean } = {}): string {
  const value = formatMoney(minor, {
    decimals: opts.decimals ?? true,
    withCurrency: false,
  });
  return opts.currency ? `${value} ${t("common.currency")}` : value;
}

function qty(qtyMilli: number): string {
  return String(qtyMilli / 1000).replace(/\.?0+$/, "") || "0";
}

function rule(width: number): string {
  return "-".repeat(width);
}

function wrap(text: string, width: number): string[] {
  if (width < 1) return [text];
  const words = text.split(/\s+/).filter(Boolean);
  const lines: string[] = [];
  let current = "";
  for (let word of words) {
    while (word.length > width) {
      if (current) {
        lines.push(current);
        current = "";
      }
      lines.push(word.slice(0, width));
      word = word.slice(width);
    }
    const candidate = `${current} ${word}`.trim();
    if (candidate.length <= width) {
      current = candidate;
    } else {
      if (current) lines.push(current);
      current = word;
    }
  }
  if (current) lines.push(current);
  return lines.length ? lines : [""];
}

function center(text: string, width: number): string {
  if (text.length >= width) return text.slice(0, width);
  const pad = Math.floor((width - text.length) / 2);
  return " ".repeat(pad) + text;
}

function centerLines(text: string, width: number): string[] {
  return wrap(text, width).map((line) => center(line, width));
}

function row(left: string, right: string, width: number): string {
  const room = Math.max(0, width - right.length - 1);
  const head = left.length > room ? left.slice(0, room) : left;
  return head + " ".repeat(Math.max(1, width - head.length - right.length)) + right;
}

/** Local `DD.MM.YYYY HH:MM` for the slip (ISO timestamps carry the offset). */
function stamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso.slice(0, 16).replace("T", " ");
  const dd = String(date.getDate()).padStart(2, "0");
  const mm = String(date.getMonth() + 1).padStart(2, "0");
  const hh = String(date.getHours()).padStart(2, "0");
  const mi = String(date.getMinutes()).padStart(2, "0");
  return `${dd}.${mm}.${date.getFullYear()} ${hh}:${mi}`;
}

/** Plain-text slip, width-limited exactly like the ESC/POS body. */
export function receiptText(receipt: Receipt, opts: { widthMm: number; footer?: string }): string {
  const width = paperChars(opts.widthMm);
  const lines: string[] = [
    center(receipt.cafe_name, width),
    ...(receipt.cafe_address ? [center(receipt.cafe_address, width)] : []),
    ...(receipt.cafe_phone ? [center(`Тел: ${receipt.cafe_phone}`, width)] : []),
    "=".repeat(width),
    `ЧЕК №${receipt.receipt_number}`,
    `Заказ №${receipt.order_id}`,
    `Дата: ${stamp(receipt.created_at)}`,
    `Кассир: ${receipt.cashier}`,
    ...(receipt.table_number !== null ? [`Стол: ${receipt.table_number}`] : []),
    rule(width),
  ];
  for (const item of receipt.items) {
    lines.push(...wrap(item.name, width));
    lines.push(row(`  ${qty(item.qty_milli)} x ${money(item.unit_price_minor)}`, money(item.line_total_minor), width));
  }
  lines.push(rule(width));
  if (receipt.discount_minor) {
    lines.push(row("Подытог", money(receipt.subtotal_minor), width));
    lines.push(row("Скидка", `-${money(receipt.discount_minor)}`, width));
  }
  lines.push(row("ИТОГО", money(receipt.total_minor, { currency: true }), width));
  for (const payment of receipt.payments) {
    lines.push(row(payment.method_name, money(payment.amount_minor), width));
  }
  if (receipt.change_minor) {
    lines.push(row("Сдача", money(receipt.change_minor), width));
  }
  lines.push("=".repeat(width));
  if (opts.footer) {
    for (const line of wrap(opts.footer, width)) lines.push(center(line, width));
  }
  lines.push(center("Спасибо за визит!", width));
  return lines.join("\n");
}

/** Test slip that exercises Cyrillic, alignment and the amount column. */
export function testSlipText(opts: { cafeName: string; widthMm: number }): string {
  const width = paperChars(opts.widthMm);
  const lines = [
    center(opts.cafeName || "CafePOS", width),
    "=".repeat(width),
    center("ТЕСТОВАЯ ПЕЧАТЬ", width),
    center(`${opts.widthMm} мм · ${width} символов`, width),
    rule(width),
    row("Проверка связи", "OK", width),
    ...centerLines("Кириллица: Съешь ещё этих мягких французских булок", width),
    row("Сумма", money(123450, { currency: true }), width),
    "=".repeat(width),
  ];
  return lines.join("\n");
}

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function slipHtml(text: string, widthMm: number): string {
  return (
    `<div class="cp-slip" style="width:${paperWidthMm(widthMm)}mm">` +
    `<pre class="cp-slip__text">${escapeHtml(text)}</pre>` +
    `</div>`
  );
}

const STYLE_ID = "cafepos-print-style";

function ensureStyle(): void {
  if (document.getElementById(STYLE_ID)) return;
  const style = document.createElement("style");
  style.id = STYLE_ID;
  // Font size is derived so a character cell is 1.5 mm wide: 32 chars fill
  // 48 mm and 48 chars fill 72 mm — the printable area of both paper sizes.
  style.textContent = `
    @page { margin: 0 }
    #${PRINT_ROOT_ID} { display: none }
    @media print {
      html, body { margin: 0 !important; padding: 0 !important; background: #fff !important }
      body > #root { display: none !important }
      body > #${PRINT_ROOT_ID} { display: block !important }
      .cp-slip { margin: 0 auto; color: #000 }
      .cp-slip__text {
        margin: 0;
        font-family: "Courier New", "Consolas", ui-monospace, monospace;
        font-size: 2.5mm;
        line-height: 1.22;
        font-weight: 600;
        white-space: pre;
        overflow: hidden;
      }
    }
  `;
  document.head.appendChild(style);
}

function printRoot(): HTMLElement {
  let root = document.getElementById(PRINT_ROOT_ID);
  if (!root) {
    root = document.createElement("div");
    root.id = PRINT_ROOT_ID;
    document.body.appendChild(root);
  }
  return root;
}

/**
 * Render a slip and open the browser print dialog exactly once.
 *
 * The browser dialog owns the copy count, so nothing here loops over
 * `copies` — that is what keeps a single press from printing twice.
 */
export function printSlip(text: string, widthMm: number): void {
  ensureStyle();
  printRoot().innerHTML = slipHtml(text, widthMm);
  window.addEventListener(
    "afterprint",
    () => {
      const root = document.getElementById(PRINT_ROOT_ID);
      if (root) root.innerHTML = "";
    },
    { once: true },
  );
  window.print();
}

/** Print a stored receipt through the workstation's default printer. */
export function printReceiptBrowser(
  receipt: Receipt,
  opts: { widthMm: number; footer?: string },
): void {
  printSlip(receiptText(receipt, opts), opts.widthMm);
}

export function printTestSlipBrowser(opts: { cafeName: string; widthMm: number }): void {
  printSlip(testSlipText(opts), opts.widthMm);
}
