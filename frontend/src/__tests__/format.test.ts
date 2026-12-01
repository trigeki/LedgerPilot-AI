import { describe, expect, it } from "vitest";

import { confidenceLevel, formatCents, formatDate, formatPercent, statusLabel } from "@/lib/format";

describe("formatCents", () => {
  it("formats integer cents without floating point drift", () => {
    expect(formatCents(123456)).toBe("$1,234.56");
    expect(formatCents(-5)).toBe("-$0.05");
    expect(formatCents(0)).toBe("$0.00");
  });
  it("renders missing values as an em dash", () => {
    expect(formatCents(null)).toBe("—");
    expect(formatCents(undefined)).toBe("—");
  });
  it("supports other currencies", () => {
    expect(formatCents(1000, "EUR")).toBe("€10.00");
  });
});

describe("confidenceLevel", () => {
  it("buckets against the review threshold", () => {
    expect(confidenceLevel(0.95)).toBe("high");
    expect(confidenceLevel(0.8)).toBe("high");
    expect(confidenceLevel(0.79)).toBe("medium");
    expect(confidenceLevel(0.2)).toBe("low");
    expect(confidenceLevel(null)).toBe("none");
    expect(confidenceLevel(0.85, 0.9)).toBe("medium");
  });
});

describe("misc formatting", () => {
  it("formats dates in UTC so they never shift by timezone", () => {
    expect(formatDate("2026-01-01")).toBe("Jan 1, 2026");
    expect(formatDate(null)).toBe("—");
  });
  it("formats percents and status labels", () => {
    expect(formatPercent(0.725, 1)).toBe("72.5%");
    expect(statusLabel("needs_review")).toBe("Needs review");
    expect(statusLabel("some_new_state")).toBe("some new state");
  });
});
