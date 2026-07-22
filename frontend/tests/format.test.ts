import { describe, expect, it } from "vitest";
import { formatMoney, formatNumber, formatPercent, formatRatio } from "../lib/format";

describe("metric formatting", () => {
  it("distinguishes missing data from zero", () => {
    expect(formatNumber(null)).toBe("—");
    expect(formatNumber(0)).toBe("0");
    expect(formatPercent(null)).toBe("—");
    expect(formatPercent(0)).toBe("0.00%");
  });

  it("formats ratios and ruble values", () => {
    expect(formatRatio(4.236)).toBe("4.24×");
    expect(formatMoney(1250)).toContain("1");
    expect(formatMoney(1250)).toContain("₽");
  });
});

