import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { TransactionsView } from "@/components/views/TransactionsView";

afterEach(() => vi.unstubAllGlobals());

function txn(id: number) {
  return {
    id, source: "bank_csv", date: "2026-01-02", description: `ROW ${id}`, vendor: null, amount_cents: -100,
    account: null, suggested_account: null, confidence: 0.9, explanation: "x", categorized_by: "ai",
    ai_provider: "mock", ai_model: "m", status: "auto_approved", review_reasons: [], injection_flags: [],
    duplicate_of_id: null, duplicate_score: null,
  };
}

describe("TransactionsView pagination", () => {
  it("pages through more than one page of transactions", async () => {
    const fetchMock = vi.fn(async (url: string) => {
      if (url.includes("/accounts")) return new Response("[]", { status: 200 });
      const offset = Number(new URL(url, "http://x").searchParams.get("offset"));
      const items = Array.from({ length: Math.min(100, 250 - offset) }, (_, i) => txn(offset + i + 1));
      return new Response(JSON.stringify({ total: 250, items }), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<TransactionsView />);
    expect(await screen.findByText("Showing 1–100 of 250 transactions")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Previous page" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Next page" }));
    await userEvent.click(await screen.findByRole("button", { name: "Next page" }));
    expect(await screen.findByText("Showing 201–250 of 250 transactions")).toBeInTheDocument();
    expect(screen.getByText("ROW 250")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next page" })).toBeDisabled();
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining("offset=200"), expect.anything());
  });
});
