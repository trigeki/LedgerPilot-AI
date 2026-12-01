"use client";

import { useId, useState } from "react";

import { Badge, ConfidenceBadge, EmptyState, ErrorBanner, Loading, PageHeader, StatusBadge } from "@/components/ui";
import { type Account, api, type Transaction } from "@/lib/api";
import { formatCents, formatDate } from "@/lib/format";
import { useApi } from "@/lib/useApi";

const STATUSES = ["", "auto_approved", "needs_review", "approved", "rejected"];
const PAGE_SIZE = 100;

export function TransactionsView() {
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(page * PAGE_SIZE) });
  if (status) params.set("status", status);
  if (query) params.set("q", query);
  const { data, error, loading, reload } = useApi<{ total: number; items: Transaction[] }>(`/transactions?${params}`);
  const accounts = useApi<Account[]>("/accounts");
  const ids = useId();

  async function recategorize(t: Transaction, accountId: number) {
    await api(`/transactions/${t.id}`, { method: "PATCH", body: JSON.stringify({ account_id: accountId }) });
    reload();
  }

  return (
    <>
      <PageHeader title="Transactions" description="Every transaction with its AI suggestion, confidence and explanation. Changing an account records a human correction in the audit trail." />
      <form
        className="mb-4 flex flex-wrap items-end gap-3"
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          setQuery(q);
          setPage(0);
        }}
      >
        <div>
          <label className="label" htmlFor={`${ids}-q`}>
            Search
          </label>
          <input id={`${ids}-q`} className="input w-64" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Vendor or description" />
        </div>
        <div>
          <label className="label" htmlFor={`${ids}-s`}>
            Status
          </label>
          <select
            id={`${ids}-s`}
            className="input"
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setPage(0);
            }}
          >
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {s ? s.replace(/_/g, " ") : "All statuses"}
              </option>
            ))}
          </select>
        </div>
        <button className="btn-secondary" type="submit">
          Apply
        </button>
        {data && (
          <p className="text-sm text-slate-600" aria-live="polite">
            {data.total === 0
              ? "0 transactions"
              : `Showing ${page * PAGE_SIZE + 1}–${Math.min((page + 1) * PAGE_SIZE, data.total)} of ${data.total} transactions`}
          </p>
        )}
      </form>
      {error && <ErrorBanner message={error} onRetry={reload} />}
      {loading && !data && <Loading />}
      {data && data.items.length === 0 && <EmptyState title="No transactions match" />}
      {data && data.items.length > 0 && (
        <div className="relative overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm" tabIndex={0} role="region" aria-label="Transactions table (scrollable)">
          <table className="table">
            <caption className="sr-only">Transactions</caption>
            <thead className="bg-slate-50">
              <tr>
                <th scope="col">Date</th>
                <th scope="col">Description</th>
                <th scope="col" className="text-right">Amount</th>
                <th scope="col">Account</th>
                <th scope="col">Confidence</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.items.map((t) => (
                <tr key={t.id}>
                  <td className="whitespace-nowrap">{formatDate(t.date)}</td>
                  <td className="max-w-md">
                    <p className="font-medium text-slate-900">{t.description}</p>
                    <p className="mt-0.5 text-xs text-slate-600">
                      {t.categorized_by === "rule" ? "Reviewer memory: " : t.categorized_by === "user" ? "Human: " : "AI: "}
                      {t.explanation}
                    </p>
                    <div className="mt-1 flex flex-wrap gap-1">
                      {t.injection_flags.length > 0 && <Badge tone="red">Injection text</Badge>}
                      {t.duplicate_of_id && <Badge tone="amber">Possible duplicate of #{t.duplicate_of_id}</Badge>}
                    </div>
                  </td>
                  <td className={`whitespace-nowrap text-right tabular-nums ${t.amount_cents < 0 ? "text-slate-900" : "text-emerald-800"}`}>
                    {formatCents(t.amount_cents)}
                  </td>
                  <td>
                    <label className="sr-only" htmlFor={`acct-${t.id}`}>
                      Account for transaction {t.id}
                    </label>
                    <select
                      id={`acct-${t.id}`}
                      className="input min-w-48 py-1"
                      value={t.account?.id ?? ""}
                      disabled={t.status === "rejected"}
                      onChange={(e) => e.target.value && void recategorize(t, Number(e.target.value))}
                    >
                      <option value="">
                        {t.suggested_account ? `Suggested: ${t.suggested_account.code} ${t.suggested_account.name}` : "Uncategorised"}
                      </option>
                      {(accounts.data ?? [])
                        .filter((a) => a.active)
                        .map((a) => (
                          <option key={a.id} value={a.id}>
                            {a.code} {a.name}
                          </option>
                        ))}
                    </select>
                  </td>
                  <td>
                    <ConfidenceBadge value={t.confidence} />
                  </td>
                  <td>
                    <StatusBadge status={t.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && data.total > PAGE_SIZE && (
        <nav aria-label="Transaction pages" className="mt-4 flex items-center gap-2">
          <button type="button" className="btn-secondary" disabled={page === 0} onClick={() => setPage((n) => n - 1)}>
            Previous page
          </button>
          <span className="text-sm text-slate-700">
            Page {page + 1} of {Math.ceil(data.total / PAGE_SIZE)}
          </span>
          <button
            type="button"
            className="btn-secondary"
            disabled={(page + 1) * PAGE_SIZE >= data.total}
            onClick={() => setPage((n) => n + 1)}
          >
            Next page
          </button>
        </nav>
      )}
    </>
  );
}
