"use client";

import { useId, useState } from "react";

import { Badge, ConfidenceBadge } from "@/components/ui";
import type { Account, DocumentRecord, ReviewItem, Transaction } from "@/lib/api";
import { formatCents, formatDate } from "@/lib/format";

export type ResolveAction = {
  action: "approve" | "correct" | "reject";
  account_id?: number;
  note?: string;
  vendor?: string;
  total?: string;
  date?: string;
};

interface Props {
  item: ReviewItem;
  accounts: Account[];
  threshold?: number;
  onResolve: (itemId: number, action: ResolveAction) => Promise<void>;
}

export function ReviewCard({ item, accounts, threshold = 0.8, onResolve }: Props) {
  const isTxn = item.entity_type === "transaction";
  const entity = item.entity;
  const suggested = entity.suggested_account;
  const [accountId, setAccountId] = useState<string>(suggested ? String(suggested.id) : "");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const doc = !isTxn ? (entity as DocumentRecord) : null;
  const [vendor, setVendor] = useState(doc?.vendor ?? "");
  const [total, setTotal] = useState(doc?.total_cents != null ? (doc.total_cents / 100).toFixed(2) : "");
  const [date, setDate] = useState(doc?.date ?? "");
  const ids = useId();

  const changedAccount = accountId !== "" && Number(accountId) !== suggested?.id;
  const docEdited =
    doc !== null &&
    (vendor !== (doc.vendor ?? "") ||
      total !== (doc.total_cents != null ? (doc.total_cents / 100).toFixed(2) : "") ||
      date !== (doc.date ?? ""));

  async function submit(action: ResolveAction["action"]) {
    setBusy(true);
    setError(null);
    const payload: ResolveAction = { action, note: note || undefined };
    if (action !== "reject") {
      if (accountId) payload.account_id = Number(accountId);
      if (doc && docEdited) {
        payload.vendor = vendor;
        payload.total = total;
        payload.date = date || undefined;
      }
    }
    try {
      await onResolve(item.id, payload);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  const heading = isTxn
    ? `${(entity as Transaction).description}`
    : `${doc?.filename} — ${doc?.vendor ?? "unknown vendor"}`;

  return (
    <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm" aria-labelledby={`${ids}-h`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-600">
            {isTxn ? "Bank transaction" : "Document"} #{item.entity_id}
          </p>
          <h2 id={`${ids}-h`} className="mt-0.5 font-semibold text-slate-900">
            {heading}
          </h2>
          <p className="mt-1 text-sm text-slate-700">
            {isTxn ? (
              <>
                {formatDate((entity as Transaction).date)} ·{" "}
                <span className="font-semibold tabular-nums">{formatCents((entity as Transaction).amount_cents)}</span>
              </>
            ) : (
              <>
                {formatDate(doc?.date)} · {doc?.invoice_number ?? "no invoice #"} · total{" "}
                <span className="font-semibold tabular-nums">{formatCents(doc?.total_cents)}</span> · {doc?.direction}
              </>
            )}
          </p>
        </div>
        <ConfidenceBadge value={entity.confidence} threshold={threshold} />
      </div>

      <ul className="mt-3 flex flex-wrap gap-2" aria-label="Why this needs review">
        {item.reasons.map((r) => (
          <li key={r.code}>
            <Badge tone={r.code === "injection_suspected" ? "red" : "amber"}>{r.label}</Badge>
          </li>
        ))}
      </ul>

      <div className="mt-3 rounded-lg bg-slate-50 p-3 text-sm text-slate-800">
        <p>
          <span className="font-semibold">AI suggestion:</span>{" "}
          {suggested ? `${suggested.code} ${suggested.name}` : "none"}
          {entity.ai_provider && (
            <span className="text-slate-600">
              {" "}
              (by {entity.ai_provider}/{entity.ai_model})
            </span>
          )}
        </p>
        {entity.explanation && <p className="mt-1 text-slate-700">{entity.explanation}</p>}
        {entity.injection_flags.length > 0 && (
          <p className="mt-2 text-red-800">
            Instruction-like text detected ({entity.injection_flags.join(", ")}). It was treated as data and ignored;
            verify this item manually.
          </p>
        )}
        {isTxn && (entity as Transaction).duplicate_of_id && (
          <p className="mt-2 text-amber-900">
            Looks like a duplicate of transaction #{(entity as Transaction).duplicate_of_id} (score{" "}
            {(entity as Transaction).duplicate_score}). Reject to exclude it, or approve to keep both.
          </p>
        )}
      </div>

      {doc && doc.validation_issues.length > 0 && (
        <div className="mt-3 text-sm">
          <p className="font-semibold text-slate-900">Deterministic checks</p>
          <ul className="mt-1 list-disc pl-5">
            {doc.validation_issues.map((v) => (
              <li key={v.code} className={v.severity === "error" ? "text-red-800" : "text-amber-900"}>
                {v.message}
              </li>
            ))}
          </ul>
        </div>
      )}

      {doc && doc.line_items.length > 0 && (
        <table className="table mt-3">
          <caption className="sr-only">Extracted line items</caption>
          <thead>
            <tr>
              <th scope="col">Line item</th>
              <th scope="col">Qty</th>
              <th scope="col" className="text-right">Amount</th>
            </tr>
          </thead>
          <tbody>
            {doc.line_items.map((li, i) => (
              <tr key={i}>
                <td>{li.description}</td>
                <td>{li.quantity}</td>
                <td className="text-right tabular-nums">{formatCents(li.amount_cents)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <form
        className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2"
        onSubmit={(e) => {
          e.preventDefault();
          void submit(changedAccount || docEdited ? "correct" : "approve");
        }}
      >
        <div>
          <label className="label" htmlFor={`${ids}-acct`}>
            Account
          </label>
          <select id={`${ids}-acct`} className="input" value={accountId} onChange={(e) => setAccountId(e.target.value)}>
            <option value="">Select an account…</option>
            {accounts
              .filter((a) => a.active)
              .map((a) => (
                <option key={a.id} value={a.id}>
                  {a.code} {a.name} ({a.type})
                </option>
              ))}
          </select>
        </div>
        <div>
          <label className="label" htmlFor={`${ids}-note`}>
            Reviewer note (optional)
          </label>
          <input id={`${ids}-note`} className="input" value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} />
        </div>
        {doc && (
          <>
            <div>
              <label className="label" htmlFor={`${ids}-vendor`}>
                Vendor / customer
              </label>
              <input id={`${ids}-vendor`} className="input" value={vendor} onChange={(e) => setVendor(e.target.value)} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="label" htmlFor={`${ids}-total`}>
                  Total
                </label>
                <input id={`${ids}-total`} className="input" inputMode="decimal" value={total} onChange={(e) => setTotal(e.target.value)} />
              </div>
              <div>
                <label className="label" htmlFor={`${ids}-date`}>
                  Date
                </label>
                <input id={`${ids}-date`} type="date" className="input" value={date} onChange={(e) => setDate(e.target.value)} />
              </div>
            </div>
          </>
        )}
        {error && (
          <p role="alert" className="text-sm text-red-800 md:col-span-2">
            {error}
          </p>
        )}
        <div className="flex flex-wrap gap-2 md:col-span-2">
          <button type="submit" className="btn-primary" disabled={busy || !accountId}>
            {changedAccount || docEdited ? "Save correction & approve" : "Approve suggestion"}
          </button>
          <button type="button" className="btn-danger" disabled={busy} onClick={() => void submit("reject")}>
            Reject{isTxn ? " (exclude from books)" : ""}
          </button>
        </div>
      </form>
    </article>
  );
}
