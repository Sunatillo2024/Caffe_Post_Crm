// Number & money formatting — single source of truth for the UI.
// All monetary values in the app are integer minor units (tyiyn; 1 KGS = 100 tyiyn).

import { t } from "../i18n";

/**
 * Format minor units as KGS with the localized currency label:
 * 150000 → "1 500 сом" (ru) / "1 500 so'm" (uz).
 *
 * This is the only money formatter in the UI. Amounts are stored as integer
 * minor units and are never converted; only the display label is localized
 * from settings (KGS is the system currency for every cafe).
 */
export function formatMoney(
  minor: number,
  opts: { decimals?: boolean; withCurrency?: boolean } = {},
): string {
  const sign = minor < 0 ? "−" : "";
  const abs = Math.abs(Math.round(minor));
  const whole = Math.floor(abs / 100);
  const frac = abs % 100;
  // ru-KG uses a space as the thousands separator; force a plain space so
  // the UI never inherits a non-breaking space from the runtime locale.
  const wholeStr = whole.toLocaleString("ru-KG").replace(/[\s\u00a0\u202f]/g, " ");
  const number =
    opts.decimals || frac !== 0
      ? `${sign}${wholeStr},${String(frac).padStart(2, "0")}`
      : `${sign}${wholeStr}`;
  if (opts.withCurrency === false) return number;
  return `${number} ${t("common.currency")}`;
}

/** Quantity from milli-units: 2000 → "2", 2500 → "2,5", 1000 → "1" */
export function formatQty(milli: number): string {
  const v = milli / 1000;
  return Number.isInteger(v) ? String(v) : String(Math.round(v * 1000) / 1000).replace(".", ",");
}

/** Duration in minutes → "1 ч 20 мин" / "35 мин" */
export function formatDuration(minutes: number): string {
  if (minutes < 1) return t("format.now");
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  if (h === 0) return t("format.min", { n: m });
  return m === 0 ? t("format.hour", { n: h }) : t("format.hourMin", { h, m });
}

export function formatDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const dd = String(d.getDate()).padStart(2, "0");
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  return `${dd}.${mm}.${d.getFullYear()}`;
}

export function formatDateTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  return `${hh}:${mm}`;
}

export function todayLabel(): string {
  const d = new Date();
  const months = t("date.months").split(",");
  const days = t("date.weekdaysFull").split(",");
  return `${days[d.getDay()]}, ${d.getDate()} ${months[d.getMonth()]}`;
}
