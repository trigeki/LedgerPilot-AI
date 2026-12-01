import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

import { DashboardView } from "@/components/views/DashboardView";

const dashboard = {
  revenue_cents: 3614501,
  expenses_cents: 3316084,
  net_income_cents: 298417,
  transaction_count: 74,
  transactions_by_status: { auto_approved: 66, needs_review: 8 },
  open_review_items: 12,
  document_count: 8,
  pending_review: { count: 8, absolute_amount_cents: 724000 },
  monthly: [{ month: "2026-09", revenue_cents: 1000000, expenses_cents: 900000 }],
  top_expense_accounts: [{ code: "7000", name: "Payroll", total_cents: 2055000, transaction_count: 3 }],
  ai_usage: { calls: 4, input_tokens: 9000, output_tokens: 2000, avg_latency_ms: 0.4, cost_usd: 0 },
};

afterEach(() => vi.unstubAllGlobals());

describe("DashboardView", () => {
  it("shows backend-computed KPIs and discloses excluded review items", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        const body = url.includes("/ai/status")
          ? { provider: "mock", model: "mock-deterministic-v1", configured: true, error: null, review_confidence_threshold: 0.8 }
          : dashboard;
        return new Response(JSON.stringify(body), { status: 200 });
      }),
    );
    render(<DashboardView />);
    expect(await screen.findByText("$36,145.01")).toBeInTheDocument();
    expect(screen.getByText("$2,984.17")).toBeInTheDocument();
    expect(screen.getByText(/8 transactions/)).toHaveTextContent("are not included in the totals");
    expect(screen.getByRole("img", { name: /Monthly revenue and expenses/ })).toBeInTheDocument();
    expect(screen.getByText(/no data leaves this machine/)).toBeInTheDocument();
  });

  it("shows an empty state with a demo button when there is no data", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(JSON.stringify({ ...dashboard, transaction_count: 0, document_count: 0 }), { status: 200 }),
      ),
    );
    render(<DashboardView />);
    expect(await screen.findByText("No financial data yet")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Load demo data" }).length).toBeGreaterThan(0);
  });

  it("shows an actionable error when the API is down", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("fail"))));
    render(<DashboardView />);
    expect((await screen.findAllByRole("alert"))[0]).toHaveTextContent(/Cannot reach the LedgerPilot API/);
  });
});
