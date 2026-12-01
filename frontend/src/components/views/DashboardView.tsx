"use client";

import Link from "next/link";
import { useState } from "react";

import { MonthlyChart } from "@/components/MonthlyChart";
import { Card, EmptyState, ErrorBanner, Loading, Notice, PageHeader, Stat } from "@/components/ui";
import { type AiStatus, type Dashboard, post } from "@/lib/api";
import { formatCents } from "@/lib/format";
import { useApi } from "@/lib/useApi";

export function DashboardView() {
  const { data, error, loading, reload } = useApi<Dashboard>("/dashboard");
  const status = useApi<AiStatus>("/ai/status");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function loadDemo() {
    setBusy(true);
    setMessage(null);
    try {
      const r = await post<{ transactions: number; documents: number }>("/demo/load");
      setMessage(`Demo loaded: ${r.transactions} synthetic bank transactions and ${r.documents} sample documents.`);
      reload();
    } catch (e) {
      setMessage(`Could not load demo: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  }

  const demoButton = (
    <button type="button" className="btn-secondary" onClick={loadDemo} disabled={busy}>
      {busy ? "Loading demo…" : "Load demo data"}
    </button>
  );

  return (
    <>
      <PageHeader
        title="Dashboard"
        description="Totals include only approved or auto-approved transactions. Items awaiting review are excluded and disclosed below."
        actions={
          <>
            {demoButton}
            <Link href="/upload" className="btn-primary">
              Upload files
            </Link>
          </>
        }
      />
      {message && <Notice tone={message.startsWith("Could not") ? "amber" : "green"}>{message}</Notice>}
      {status.data && (
        <p className="mb-4 text-xs text-slate-600">
          AI provider: <strong className="text-slate-800">{status.data.provider}</strong> ({status.data.model})
          {status.data.provider === "mock" && " — deterministic offline mode, no data leaves this machine."}
          {!status.data.configured && <span className="ml-2 font-semibold text-red-700">{status.data.error}</span>}
        </p>
      )}
      {error && <ErrorBanner message={error} onRetry={reload} />}
      {loading && !data && <Loading />}
      {data && data.transaction_count === 0 && data.document_count === 0 && (
        <EmptyState title="No financial data yet">
          Upload a bank CSV or invoice, or explore with synthetic data. <div className="mt-4">{demoButton}</div>
        </EmptyState>
      )}
      {data && (data.transaction_count > 0 || data.document_count > 0) && (
        <>
          <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
            <Stat label="Revenue" value={formatCents(data.revenue_cents)} />
            <Stat label="Expenses" value={formatCents(data.expenses_cents)} />
            <Stat
              label="Net income"
              value={formatCents(data.net_income_cents)}
              tone={data.net_income_cents >= 0 ? "positive" : "negative"}
            />
            <Stat label="Transactions" value={String(data.transaction_count)} hint={`${data.document_count} documents`} />
            <Stat
              label="Open review items"
              value={String(data.open_review_items)}
              hint={data.open_review_items ? "Needs human decision" : "All clear"}
            />
          </dl>
          {data.pending_review.count > 0 && (
            <Notice tone="amber">
              {data.pending_review.count} transaction{data.pending_review.count === 1 ? "" : "s"} (
              {formatCents(data.pending_review.absolute_amount_cents)} gross) await review and are not included in the totals
              above. <Link className="font-semibold underline" href="/review">Open the review queue</Link>.
            </Notice>
          )}
          <div className="mt-6 grid grid-cols-1 gap-4 xl:grid-cols-3">
            <Card title="Monthly revenue vs expenses" className="xl:col-span-2">
              <MonthlyChart data={data.monthly} />
            </Card>
            <Card title="Top expense accounts">
              <ul className="divide-y divide-slate-100">
                {data.top_expense_accounts.map((a) => (
                  <li key={a.code} className="flex justify-between gap-2 py-2 text-sm">
                    <span className="text-slate-800">
                      {a.code} {a.name}
                    </span>
                    <span className="tabular-nums text-slate-900">{formatCents(a.total_cents)}</span>
                  </li>
                ))}
                {data.top_expense_accounts.length === 0 && <li className="text-sm text-slate-600">None yet.</li>}
              </ul>
            </Card>
            <Card title="Transactions by status">
              <ul className="space-y-1 text-sm">
                {Object.entries(data.transactions_by_status).map(([k, v]) => (
                  <li key={k} className="flex justify-between">
                    <span className="capitalize text-slate-700">{k.replace(/_/g, " ")}</span>
                    <span className="tabular-nums">{v}</span>
                  </li>
                ))}
              </ul>
            </Card>
            <Card title="AI usage" className="xl:col-span-2">
              <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
                <div>
                  <dt className="text-slate-600">Calls</dt>
                  <dd className="font-semibold tabular-nums">{data.ai_usage.calls}</dd>
                </div>
                <div>
                  <dt className="text-slate-600">Tokens (in / out)</dt>
                  <dd className="font-semibold tabular-nums">
                    {data.ai_usage.input_tokens.toLocaleString()} / {data.ai_usage.output_tokens.toLocaleString()}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-600">Avg latency</dt>
                  <dd className="font-semibold tabular-nums">{data.ai_usage.avg_latency_ms} ms</dd>
                </div>
                <div>
                  <dt className="text-slate-600">Estimated cost</dt>
                  <dd className="font-semibold tabular-nums">
                    {data.ai_usage.cost_usd === null ? "Not configured" : `$${data.ai_usage.cost_usd.toFixed(4)}`}
                  </dd>
                </div>
              </dl>
              <p className="mt-3 text-xs text-slate-600">
                Details on the <Link className="underline" href="/settings">Settings</Link> page.
              </p>
            </Card>
          </div>
        </>
      )}
    </>
  );
}
