"use client";

import { useId, useState } from "react";

import { Badge, ErrorBanner, Loading, PageHeader } from "@/components/ui";
import type { AuditEvent } from "@/lib/api";
import { useApi } from "@/lib/useApi";

const FILTERS = [
  { value: "", label: "All events" },
  { value: "ai.", label: "AI calls" },
  { value: "transaction.", label: "AI categorisations" },
  { value: "review.", label: "Human decisions" },
  { value: "document.", label: "Documents" },
  { value: "duplicate.", label: "Duplicates" },
  { value: "reconciliation.", label: "Reconciliation" },
  { value: "import.", label: "Imports" },
];

const ACTOR_TONE = { ai: "blue", user: "green", system: "slate" } as const;

export function AuditView() {
  const ids = useId();
  const [filter, setFilter] = useState("");
  const qs = new URLSearchParams({ limit: "300" });
  if (filter) qs.set("event_type", filter);
  const events = useApi<AuditEvent[]>(`/audit?${qs}`);
  const verify = useApi<{ valid: boolean; events_checked: number; first_invalid_event_id: number | null }>("/audit/verify");

  return (
    <>
      <PageHeader
        title="Audit trail"
        description="Append-only log of AI recommendations, human corrections and processing events. Each entry is chained to the previous one with SHA-256 so edits or deletions are detectable."
        actions={
          verify.data && (
            <span role="status">
              <Badge tone={verify.data.valid ? "green" : "red"}>
                {verify.data.valid
                  ? `Chain verified (${verify.data.events_checked} events)`
                  : `Chain broken at event #${verify.data.first_invalid_event_id}`}
              </Badge>
            </span>
          )
        }
      />
      <div className="mb-4 w-64">
        <label className="label" htmlFor={`${ids}-f`}>
          Filter
        </label>
        <select id={`${ids}-f`} className="input" value={filter} onChange={(e) => setFilter(e.target.value)}>
          {FILTERS.map((f) => (
            <option key={f.value} value={f.value}>
              {f.label}
            </option>
          ))}
        </select>
      </div>
      {events.error && <ErrorBanner message={events.error} onRetry={events.reload} />}
      {events.loading && !events.data && <Loading />}
      <ol className="space-y-2">
        {events.data?.map((e) => (
          <li key={e.id} className="rounded-lg border border-slate-200 bg-white p-3 text-sm shadow-sm">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs text-slate-600">#{e.id}</span>
              <Badge tone={ACTOR_TONE[e.actor as keyof typeof ACTOR_TONE] ?? "slate"}>{e.actor}</Badge>
              <span className="font-semibold text-slate-900">{e.event_type}</span>
              {e.entity_type && (
                <span className="text-slate-600">
                  {e.entity_type} #{e.entity_id}
                </span>
              )}
              <time className="ml-auto text-xs text-slate-600" dateTime={e.ts}>
                {new Date(e.ts).toLocaleString()}
              </time>
            </div>
            <details className="mt-1">
              <summary className="cursor-pointer text-xs text-indigo-700">Details</summary>
              <pre tabIndex={0} aria-label={`Event ${e.id} details`} className="mt-2 max-h-64 overflow-auto rounded bg-slate-50 p-2 text-xs text-slate-800">
                {JSON.stringify(e.payload, null, 2)}
              </pre>
              <p className="mt-1 break-all font-mono text-[11px] text-slate-600">hash {e.hash}</p>
            </details>
          </li>
        ))}
      </ol>
    </>
  );
}
