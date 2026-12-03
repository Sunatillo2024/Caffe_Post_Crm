// Receipt slip layout + browser print plumbing (58 mm XP-58C).

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Receipt } from "./api";
import {
  paperChars,
  printSlip,
  receiptText,
  testSlipText,
  transportOf,
} from "./print";

function receipt(overrides: Partial<Receipt> = {}): Receipt {
  return {
    receipt_number: 42,
    business_date: "2026-12-03",
    created_at: "2026-12-03T14:05:00+06:00",
    order_id: 7,
    table_number: 3,
    cafe_name: "Choyxona",
    cafe_address: "ул. Киевская 12",
    cafe_phone: "+996 700 000 000",
    cashier: "Айгуль",
    items: [
      { name: "Плов", qty_milli: 2000, unit_price_minor: 25000, line_total_minor: 50000 },
      { name: "Чай зелёный", qty_milli: 1000, unit_price_minor: 12000, line_total_minor: 12000 },
    ],
    subtotal_minor: 62000,
    discount_minor: 0,
    total_minor: 62000,
    payments: [{ method_name: "Наличные", amount_minor: 62000, change_minor: 0 }],
    change_minor: 0,
    ...overrides,
  };
}

describe("receiptText", () => {
  it("keeps every 58 mm line within 32 characters", () => {
    const text = receiptText(receipt(), { widthMm: 58, footer: "СПАСИБО! Ждём вас снова" });
    for (const line of text.split("\n")) {
      expect(line.length).toBeLessThanOrEqual(32);
    }
  });

  it("wraps a product name without losing characters", () => {
    const long = "Сверхдлинноеблюдобезпробеловкотороенужноперенести";
    const text = receiptText(
      receipt({ items: [{ name: long, qty_milli: 1000, unit_price_minor: 1000, line_total_minor: 1000 }] }),
      { widthMm: 58 },
    );
    expect(text).toContain("ЧЕК №42");
    expect(text.replace(/\s/g, "")).toContain(long);
  });

  it("prints the figures from the stored receipt, not recalculated ones", () => {
    const text = receiptText(receipt({ total_minor: 62000, discount_minor: 5000 }), {
      widthMm: 58,
    });
    expect(text).toContain("ИТОГО");
    expect(text).toContain("620,00");
    expect(text).toContain("Скидка");
    expect(text).toContain("50,00");
    expect(text).toContain("Наличные");
  });

  it("uses 48 characters at 80 mm", () => {
    const text = receiptText(receipt(), { widthMm: 80 });
    expect(Math.max(...text.split("\n").map((l) => l.length))).toBe(48);
    expect(paperChars(80)).toBe(48);
  });

  it("escapes nothing that the layout relies on and keeps column alignment", () => {
    const text = receiptText(receipt(), { widthMm: 58 });
    const total = text.split("\n").find((l) => l.startsWith("ИТОГО"))!;
    expect(total).toHaveLength(32);
    expect(total.endsWith("620,00 сом")).toBe(true);
  });
});

describe("testSlipText", () => {
  it("exercises Cyrillic, amount and width", () => {
    const text = testSlipText({ cafeName: "Choyxona", widthMm: 58 });
    expect(text).toContain("ТЕСТОВАЯ ПЕЧАТЬ");
    expect(text).toContain("Кириллица");
    expect(text).toContain("58 мм · 32 символов");
    for (const line of text.split("\n")) expect(line.length).toBeLessThanOrEqual(32);
  });
});

describe("transportOf", () => {
  it("defaults to the browser so a Wi-Fi client prints locally", () => {
    expect(transportOf(undefined)).toBe("browser");
    expect(transportOf({})).toBe("browser");
    expect(transportOf({ transport: "native" })).toBe("native");
    expect(transportOf({ transport: "usb" })).toBe("browser");
  });
});

describe("printSlip", () => {
  let printMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    printMock = vi.fn();
    window.print = printMock as unknown as () => void;
  });

  afterEach(() => {
    document.getElementById("cafepos-print-root")?.remove();
    document.getElementById("cafepos-print-style")?.remove();
  });

  it("calls the print dialog exactly once and reuses a single slip root", () => {
    printSlip("ЧЕК №1", 58);
    printSlip("ЧЕК №2", 58);

    expect(printMock).toHaveBeenCalledTimes(2);
    expect(document.querySelectorAll("#cafepos-print-root")).toHaveLength(1);
    expect(document.querySelectorAll(".cp-slip")).toHaveLength(1);
    expect(document.querySelector(".cp-slip")!.textContent).toBe("ЧЕК №2");
    expect(document.querySelectorAll("#cafepos-print-style")).toHaveLength(1);
  });

  it("marks up the slip for 58 mm paper without HTML injection", () => {
    printSlip("<script>x</script>", 58);
    const slip = document.querySelector(".cp-slip") as HTMLElement;
    expect(slip.style.width).toBe("48mm");
    expect(slip.querySelector("script")).toBeNull();
    expect(slip.textContent).toContain("<script>");
  });
});
