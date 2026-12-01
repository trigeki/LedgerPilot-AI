"use client";

import { useState } from "react";

import { Badge, ConfidenceBadge, EmptyState, ErrorBanner, Loading, PageHeader, StatusBadge } from "@/components/ui";
import { type DocumentRecord, post } from "@/lib/api";
import { formatCents, formatDate } from "@/lib/format";
import { useApi } from "@/lib/useApi";

export function DocumentsView() {
  const { data, error, loading, reload } = useApi<DocumentRecord[]>("/documents");
  const [message, setMessage] = useState<string | null>(null);

  async function postToLedger(d: DocumentRecord) {
    setMessage(null);
    try {
      await post(`/documents/${d.id}/post`);
      setMessage(`Posted ${d.filename} to the ledger.`);
      reload();
    } catch (e) {
      setMessage((e as Error).message);
    }
  }

  return (
    <>
      <PageHeader
        title="Documents"
        description="Receipts and invoices with AI-extracted fields. The line-item sum and subtotal + tax = total are recomputed in code, never by the model."
      />
      {message && (
        <p role="status" className="mb-4 rounded-lg border border-slate-200 bg-white p-3 text-sm text-slate-800">
          {message}
        </p>
      )}
      {error && <ErrorBanner message={error} onRetry={reload} />}
      {loading && !data && <Loading />}
      {data && data.length === 0 && <EmptyState title="No documents uploaded yet" />}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        {data?.map((d) => (
          <article key={d.id} className="min-w-0 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h2 className="font-semibold text-slate-900">{d.vendor ?? "Unknown vendor"}</h2>
                <p className="text-xs text-slate-600">
                  #{d.id} · {d.filename} · {d.doc_type} · {d.direction}
                </p>
              </div>
              <div className="flex flex-wrap gap-1">
                <StatusBadge status={d.status} />
                <ConfidenceBadge value={d.confidence} />
              </div>
            </div>
            <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-4">
              <div>
                <dt className="text-slate-600">Date</dt>
                <dd>{formatDate(d.date)}</dd>
              </div>
              <div>
                <dt className="text-slate-600">Invoice #</dt>
                <dd>{d.invoice_number ?? "—"}</dd>
              </div>
              <div>
                <dt className="text-slate-600">Tax</dt>
                <dd className="tabular-nums">{formatCents(d.tax_cents)}</dd>
              </div>
              <div>
                <dt className="text-slate-600">Total</dt>
                <dd className="font-semibold tabular-nums">{formatCents(d.total_cents)}</dd>
              </div>
            </dl>
            <p className="mt-2 text-sm text-slate-700">
              Account: {d.suggested_account ? `${d.suggested_account.code} ${d.suggested_account.name}` : "—"}
              {d.computed_line_total_cents !== null && (
                <span className="text-slate-600"> · line items sum (computed): {formatCents(d.computed_line_total_cents)}</span>
              )}
            </p>
            <div className="mt-2 flex flex-wrap gap-1">
              {d.injection_flags.length > 0 && <Badge tone="red">Instruction-like text detected</Badge>}
              {d.duplicate_of_id && <Badge tone="amber">Duplicate of #{d.duplicate_of_id}</Badge>}
              {d.validation_issues.map((v) => (
                <Badge key={v.code} tone={v.severity === "error" ? "red" : "amber"} title={v.message}>
                  {v.code.replace(/_/g, " ")}
                </Badge>
              ))}
              {d.posted_transaction_id && <Badge tone="green">Posted as transaction #{d.posted_transaction_id}</Badge>}
            </div>
            {(d.status === "processed" || d.status === "approved") && !d.posted_transaction_id && !d.duplicate_of_id && (
              <button type="button" className="btn-secondary mt-3" onClick={() => void postToLedger(d)}>
                Post to ledger (no bank match)
              </button>
            )}
          </article>
        ))}
      </div>
    </>
  );
}
