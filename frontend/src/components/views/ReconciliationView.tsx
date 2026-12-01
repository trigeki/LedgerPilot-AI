"use client";

import { useState } from "react";

import { Card, EmptyState, ErrorBanner, Loading, PageHeader, Stat, StatusBadge } from "@/components/ui";
import { post, type ReconMatch, type ReconReport } from "@/lib/api";
import { formatCents, formatDate } from "@/lib/format";
import { useApi } from "@/lib/useApi";

type Tab = "matched" | "unresolved" | "unmatched_transactions" | "unmatched_documents";

export function ReconciliationView() {
  const { data, error, loading, reload, setData } = useApi<ReconReport>("/reconciliation/report");
  const [tab, setTab] = useState<Tab>("unresolved");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  async function run() {
    setBusy(true);
    setActionError(null);
    try {
      setData(await post<ReconReport>("/reconciliation/run"));
    } catch (e) {
      setActionError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function decide(m: ReconMatch, decision: "confirm" | "reject") {
    setActionError(null);
    try {
      await post(`/reconciliation/matches/${m.match_id}/${decision}`);
      reload();
    } catch (e) {
      setActionError((e as Error).message);
    }
  }

  const tabs: { id: Tab; label: string; count: number }[] = data
    ? [
        { id: "unresolved", label: "Unresolved", count: data.summary.unresolved },
        { id: "matched", label: "Matched", count: data.summary.matched },
        { id: "unmatched_transactions", label: "Unmatched bank lines", count: data.summary.unmatched_transactions },
        { id: "unmatched_documents", label: "Unmatched documents", count: data.summary.unmatched_documents },
      ]
    : [];

  return (
    <>
      <PageHeader
        title="Reconciliation"
        description="Bank transactions are matched to invoices and receipts by exact amount, date window and vendor similarity. Near-amount or ambiguous pairs are marked unresolved for a human to confirm or reject."
        actions={
          <button type="button" className="btn-primary" onClick={() => void run()} disabled={busy}>
            {busy ? "Running…" : "Run reconciliation"}
          </button>
        }
      />
      {(error || actionError) && <ErrorBanner message={(error || actionError) as string} onRetry={reload} />}
      {loading && !data && <Loading />}
      {data && (
        <>
          <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Stat label="Matched" value={String(data.summary.matched)} hint={formatCents(data.summary.matched_amount_cents)} />
            <Stat label="Unresolved" value={String(data.summary.unresolved)} />
            <Stat
              label="Unmatched bank lines"
              value={String(data.summary.unmatched_transactions)}
              hint={formatCents(data.summary.unmatched_transaction_amount_cents)}
            />
            <Stat label="Unmatched documents" value={String(data.summary.unmatched_documents)} />
          </dl>
          <div role="tablist" aria-label="Reconciliation results" className="mt-6 flex flex-wrap gap-2">
            {tabs.map((t) => (
              <button
                key={t.id}
                role="tab"
                id={`tab-${t.id}`}
                aria-selected={tab === t.id}
                aria-controls={`panel-${t.id}`}
                className={tab === t.id ? "btn-primary" : "btn-secondary"}
                onClick={() => setTab(t.id)}
              >
                {t.label} ({t.count})
              </button>
            ))}
          </div>
          <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} className="mt-4">
            {(tab === "matched" || tab === "unresolved") && (
              <MatchList matches={data[tab]} onDecide={decide} />
            )}
            {tab === "unmatched_transactions" && (
              <Card>
                {data.unmatched_transactions.length === 0 ? (
                  <p className="text-sm text-slate-600">None.</p>
                ) : (
                  <table className="table">
                    <caption className="sr-only">Bank transactions with no matching document</caption>
                    <thead>
                      <tr>
                        <th scope="col">Date</th>
                        <th scope="col">Description</th>
                        <th scope="col" className="text-right">Amount</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {data.unmatched_transactions.map((t) => (
                        <tr key={t.id}>
                          <td>{formatDate(t.date)}</td>
                          <td>{t.description}</td>
                          <td className="text-right tabular-nums">{formatCents(t.amount_cents)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </Card>
            )}
            {tab === "unmatched_documents" && (
              <Card>
                <p className="mb-2 text-sm text-slate-600">
                  Possibly unpaid invoices, cash purchases, or payments from another account.
                </p>
                <ul className="divide-y divide-slate-100 text-sm">
                  {data.unmatched_documents.map((d) => (
                    <li key={d.id} className="flex justify-between gap-2 py-2">
                      <span>
                        {d.vendor ?? d.filename} · {d.invoice_number ?? "no #"} · {formatDate(d.date)}
                      </span>
                      <span className="tabular-nums">{formatCents(d.total_cents)}</span>
                    </li>
                  ))}
                  {data.unmatched_documents.length === 0 && <li className="text-slate-600">None.</li>}
                </ul>
              </Card>
            )}
          </div>
        </>
      )}
    </>
  );
}

function MatchList({ matches, onDecide }: { matches: ReconMatch[]; onDecide: (m: ReconMatch, d: "confirm" | "reject") => void }) {
  if (matches.length === 0) return <EmptyState title="Nothing here" />;
  return (
    <ul className="space-y-3">
      {matches.map((m) => (
        <li key={m.match_id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <StatusBadge status={m.status} />
            <span className="text-xs text-slate-600">Match score {m.score.toFixed(2)}</span>
          </div>
          <div className="mt-2 grid grid-cols-1 gap-3 text-sm md:grid-cols-2">
            <div>
              <p className="text-xs font-semibold uppercase text-slate-600">Bank</p>
              <p>{m.transaction.description}</p>
              <p className="text-slate-700">
                {formatDate(m.transaction.date)} · <span className="tabular-nums">{formatCents(m.transaction.amount_cents)}</span>
              </p>
            </div>
            <div>
              <p className="text-xs font-semibold uppercase text-slate-600">Document</p>
              <p>
                {m.document.vendor} · {m.document.invoice_number ?? m.document.filename}
              </p>
              <p className="text-slate-700">
                {formatDate(m.document.date)} · <span className="tabular-nums">{formatCents(m.document.total_cents)}</span>
              </p>
            </div>
          </div>
          <p className="mt-2 text-xs text-slate-700">
            {m.reasons.join(" · ")}
            {m.amount_difference_cents !== 0 && (
              <strong className="text-amber-900"> · difference {formatCents(m.amount_difference_cents)}</strong>
            )}
          </p>
          {m.status !== "confirmed" && (
            <div className="mt-3 flex gap-2">
              <button type="button" className="btn-secondary" onClick={() => onDecide(m, "confirm")}>
                Confirm match
              </button>
              <button type="button" className="btn-secondary" onClick={() => onDecide(m, "reject")}>
                Not a match
              </button>
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}
