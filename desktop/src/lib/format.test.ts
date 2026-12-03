import { afterEach, describe, expect, it } from "vitest";

import { formatMoney, formatQty } from "./format";
import { setLocale } from "../i18n";

afterEach(() => setLocale("ru"));

describe("formatMoney (KGS)", () => {
  it("formats whole som with a space thousands separator and currency", () => {
    expect(formatMoney(150000)).toBe("1 500 сом");
    expect(formatMoney(123456789)).toBe("1 234 567,89 сом");
  });

  it("shows minor units when they are non-zero or requested", () => {
    expect(formatMoney(150050)).toBe("1 500,50 сом");
    expect(formatMoney(150000, { decimals: true })).toBe("1 500,00 сом");
    expect(formatMoney(150000, { withCurrency: false })).toBe("1 500");
  });

  it("keeps the sign and localizes the label for Uzbek", () => {
    expect(formatMoney(-50000)).toBe("−500 сом");
    setLocale("uz");
    expect(formatMoney(150000)).toBe("1 500 so'm");
  });
});

describe("formatQty", () => {
  it("converts milli-units without trailing zeros", () => {
    expect(formatQty(1000)).toBe("1");
    expect(formatQty(2500)).toBe("2,5");
    expect(formatQty(125)).toBe("0,125");
  });
});
