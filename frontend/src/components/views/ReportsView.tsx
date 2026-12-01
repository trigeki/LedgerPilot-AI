"use client";

import { useId, useState } from "react";

import { Card, ErrorBanner, Loading, Notice, PageHeader } from "@/components/ui";
import type { Pnl, PnlRow } from "@/lib/api";
import { formatCents } from "@/lib/format";
import { useApi } from "@/lib/useApi";

const EXPORTS = [
  { dataset: "transactions", label: "Transactions" },
  { dataset: "pnl", label: "Profit & loss" },
  { dataset: "reconciliation", label: "Reconciliation" },
  { dataset: "audit", label: "Audit trail" },
];

export function ReportsView() {
  const ids = useId();
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [range, setRange] = useState({ start: "", end: "" });
  const qs = new URLSearchParams();
  if (range.start) qs.set("start", range.start);
  if (range.end) qs.set("end", range.end);
  const { data, error, loading, reload } = useApi<Pnl>(`/reports/pnl?${qs}`);

  return (
    <>
      <PageHeader
        title="Reports & export"
        description="Profit and loss on a cash basis, computed from stored integer-cent amounts of approved transactions only."
      />
      <form
        className="mb-4 flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          setRange({ start, end });
        }}
      >
        <div>
          <label className="label" htmlFor={`${ids}-start`}>
            From
          </label>
          <input id={`${ids}-start`} type="date" className="input" value={start} onChange={(e) => setStart(e.target.value)} />
        </div>
        <div>
          <label className="label" htmlFor={`${ids}-end`}>
            To
          </label>
          <input id={`${ids}-end`} type="date" className="input" value={end} onChange={(e) => setEnd(e.target.value)} />
        </div>
        <button className="btn-secondary" type="submit">
          Update report
        </button>
      </form>
      {error && <ErrorBanner message={error} onRetry={reload} />}
      {loading && !data && <Loading />}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        {data && (
          <Card title="Profit and loss" className="xl:col-span-2">
            {data.excluded_pending_review.count > 0 && (
              <Notice tone="amber">
                {data.excluded_pending_review.count} transactions ({formatCents(data.excluded_pending_review.absolute_amount_cents)}{" "}
                gross) are awaiting review and are excluded from this report.
              </Notice>
            )}
            <table className="table">
              <caption className="sr-only">Profit and loss statement</caption>
              <thead>
                <tr>
                  <th scope="col">Account</th>
                  <th scope="col" className="text-right">Amount</th>
                </tr>
              </thead>
              <tbody>
                <Section title="Revenue" rows={data.revenue} total={data.total_revenue_cents} />
                <Section title="Cost of goods sold" rows={data.cogs} total={data.total_cogs_cents} />
                <tr className="border-t border-slate-300 font-semibold">
                  <th scope="row" className="px-3 py-2 text-left">Gross profit</th>
                  <td className="text-right tabular-nums">{formatCents(data.gross_profit_cents)}</td>
                </tr>
                <Section title="Operating expenses" rows={data.expenses} total={data.total_expenses_cents} />
                <tr className="border-t-2 border-slate-900 text-base font-bold">
                  <th scope="row" className="px-3 py-2 text-left">Net income</th>
                  <td className={`text-right tabular-nums ${data.net_income_cents < 0 ? "text-red-700" : "text-emerald-800"}`}>
                    {formatCents(data.net_income_cents)}
                  </td>
                </tr>
              </tbody>
            </table>
          </Card>
        )}
        <Card title="Export">
          <p className="mb-3 text-sm text-slate-600">
            Spreadsheet cells starting with =, +, - or @ are escaped to prevent formula injection.
          </p>
          <ul className="space-y-2">
            {EXPORTS.map((e) => (
              <li key={e.dataset} className="flex items-center justify-between gap-2 text-sm">
                <span>{e.label}</span>
                <span className="flex gap-2">
                  <a className="btn-secondary px-2.5 py-1" href={`/api/exports/${e.dataset}.csv`} download>
                    CSV<span className="sr-only"> export of {e.label}</span>
                  </a>
                  <a className="btn-secondary px-2.5 py-1" href={`/api/exports/${e.dataset}.xlsx`} download>
                    Excel<span className="sr-only"> export of {e.label}</span>
                  </a>
                </span>
              </li>
            ))}
            <li className="pt-2">
              <a className="btn-primary w-full" href="/api/exports/all.xlsx" download>
                Download full workbook (Excel)
              </a>
            </li>
          </ul>
        </Card>
      </div>
    </>
  );
}

function Section({ title, rows, total }: { title: string; rows: PnlRow[]; total: number }) {
  return (
    <>
      <tr>
        <th scope="rowgroup" colSpan={2} className="bg-slate-50 px-3 py-2 text-left text-xs font-semibold uppercase text-slate-700">
          {title}
        </th>
      </tr>
      {rows.map((r) => (
        <tr key={r.code}>
          <td className="pl-6">
            {r.code} {r.name} <span className="text-xs text-slate-600">({r.transaction_count})</span>
          </td>
          <td className="text-right tabular-nums">{formatCents(r.total_cents)}</td>
        </tr>
      ))}
      <tr className="font-semibold">
        <td>Total {title.toLowerCase()}</td>
        <td className="text-right tabular-nums">{formatCents(total)}</td>
      </tr>
    </>
  );
}
