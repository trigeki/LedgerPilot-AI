"use client";

import { useId, useState } from "react";

import { Badge, Card, ErrorBanner, Notice, PageHeader } from "@/components/ui";
import { type Account, type AccountType, type AiStatus, type AiUsage, del, post, put } from "@/lib/api";
import { formatPercent } from "@/lib/format";
import { useApi } from "@/lib/useApi";

const TYPES: AccountType[] = ["revenue", "cogs", "expense", "asset", "liability", "equity"];

export function SettingsView() {
  const status = useApi<AiStatus>("/ai/status");
  const usage = useApi<AiUsage>("/ai/usage");
  const accounts = useApi<Account[]>("/accounts");
  const [message, setMessage] = useState<{ tone: "green" | "amber"; text: string } | null>(null);

  return (
    <>
      <PageHeader title="Settings" description="AI provider status, usage metering, chart of accounts and data controls." />
      {message && <Notice tone={message.tone}>{message.text}</Notice>}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <Card title="AI provider">
          {status.data && (
            <dl className="grid grid-cols-2 gap-2 text-sm">
              <dt className="text-slate-600">Provider</dt>
              <dd>
                {status.data.provider}{" "}
                <Badge tone={status.data.configured ? "green" : "red"}>{status.data.configured ? "configured" : "not configured"}</Badge>
              </dd>
              <dt className="text-slate-600">Model</dt>
              <dd className="font-mono text-xs">{status.data.model}</dd>
              <dt className="text-slate-600">Review threshold</dt>
              <dd>{formatPercent(status.data.review_confidence_threshold)}</dd>
              <dt className="text-slate-600">Cost tracking</dt>
              <dd>{status.data.cost_tracking_enabled ? "enabled" : "set AI_INPUT/OUTPUT_COST_PER_MTOK to enable"}</dd>
            </dl>
          )}
          <p className="mt-3 text-xs text-slate-600">
            Change the provider with the <code>AI_PROVIDER</code> environment variable (mock, openai, anthropic, local) and
            restart the API. API keys are read from the server environment only and are never shown here.
          </p>
        </Card>
        <Card title="AI usage by operation">
          {usage.data && usage.data.by_operation.length === 0 && <p className="text-sm text-slate-600">No AI calls yet.</p>}
          {usage.data && usage.data.by_operation.length > 0 && (
            <div className="relative overflow-x-auto" tabIndex={0} role="region" aria-label="AI usage table (scrollable)">
              <table className="table">
                <caption className="sr-only">AI usage</caption>
                <thead>
                  <tr>
                    <th scope="col">Operation</th>
                    <th scope="col">Calls</th>
                    <th scope="col">Tokens in/out</th>
                    <th scope="col">Avg ms</th>
                    <th scope="col">Cost</th>
                    <th scope="col">Failures</th>
                  </tr>
                </thead>
                <tbody>
                  {usage.data.by_operation.map((u) => (
                    <tr key={`${u.provider}-${u.operation}`}>
                      <td>
                        {u.operation}
                        <span className="block text-xs text-slate-600">{u.provider}</span>
                      </td>
                      <td className="tabular-nums">{u.calls}</td>
                      <td className="tabular-nums">
                        {u.input_tokens.toLocaleString()} / {u.output_tokens.toLocaleString()}
                      </td>
                      <td className="tabular-nums">{u.avg_latency_ms}</td>
                      <td className="tabular-nums">{u.cost_usd === null ? "n/a" : `$${u.cost_usd.toFixed(4)}`}</td>
                      <td className="tabular-nums">{u.failures}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {usage.data.tokens_estimated && (
                <p className="mt-2 text-xs text-slate-600">Mock-provider token counts are estimates (characters ÷ 4).</p>
              )}
            </div>
          )}
        </Card>
        <AccountsCard accounts={accounts.data ?? []} reload={accounts.reload} onMessage={setMessage} />
        <DataCard onMessage={setMessage} />
      </div>
    </>
  );
}

function AccountsCard({
  accounts,
  reload,
  onMessage,
}: {
  accounts: Account[];
  reload: () => void;
  onMessage: (m: { tone: "green" | "amber"; text: string }) => void;
}) {
  const ids = useId();
  const [form, setForm] = useState({ code: "", name: "", type: "expense" as AccountType, keywords: "" });
  const [editing, setEditing] = useState<Account | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const body = {
      code: form.code.trim(),
      name: form.name.trim(),
      type: form.type,
      description: editing?.description ?? "",
      keywords: form.keywords.split(",").map((k) => k.trim()).filter(Boolean),
      active: true,
    };
    try {
      if (editing) await put(`/accounts/${editing.id}`, body);
      else await post("/accounts", body);
      onMessage({ tone: "green", text: `Account ${body.code} saved.` });
      setForm({ code: "", name: "", type: "expense", keywords: "" });
      setEditing(null);
      reload();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <Card title="Chart of accounts" className="xl:col-span-2">
      <form onSubmit={save} className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-5" aria-label={editing ? "Edit account" : "Add account"}>
        <div>
          <label className="label" htmlFor={`${ids}-code`}>
            Code
          </label>
          <input id={`${ids}-code`} required className="input" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} />
        </div>
        <div>
          <label className="label" htmlFor={`${ids}-name`}>
            Name
          </label>
          <input id={`${ids}-name`} required className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        </div>
        <div>
          <label className="label" htmlFor={`${ids}-type`}>
            Type
          </label>
          <select id={`${ids}-type`} className="input" value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value as AccountType })}>
            {TYPES.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="label" htmlFor={`${ids}-kw`}>
            Keywords (comma-separated)
          </label>
          <input id={`${ids}-kw`} className="input" value={form.keywords} onChange={(e) => setForm({ ...form, keywords: e.target.value })} />
        </div>
        <div className="flex items-end gap-2">
          <button className="btn-primary" type="submit">
            {editing ? "Save changes" : "Add account"}
          </button>
          {editing && (
            <button
              className="btn-secondary"
              type="button"
              onClick={() => {
                setEditing(null);
                setForm({ code: "", name: "", type: "expense", keywords: "" });
              }}
            >
              Cancel
            </button>
          )}
        </div>
        {error && (
          <p role="alert" className="text-sm text-red-800 md:col-span-5">
            {error}
          </p>
        )}
      </form>
      <div className="relative max-h-96 overflow-auto" tabIndex={0} role="region" aria-label="Accounts table (scrollable)">
        <table className="table">
          <caption className="sr-only">Accounts</caption>
          <thead>
            <tr>
              <th scope="col">Code</th>
              <th scope="col">Name</th>
              <th scope="col">Type</th>
              <th scope="col">Keywords</th>
              <th scope="col">
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {accounts.map((a) => (
              <tr key={a.id} className={a.active ? "" : "opacity-60"}>
                <td className="font-mono">{a.code}</td>
                <td>
                  {a.name} {!a.active && <Badge>inactive</Badge>}
                </td>
                <td>{a.type}</td>
                <td className="max-w-sm text-xs text-slate-600">{a.keywords.join(", ")}</td>
                <td className="whitespace-nowrap text-right">
                  <button
                    type="button"
                    className="text-sm font-semibold text-indigo-700 underline"
                    onClick={() => {
                      setEditing(a);
                      setForm({ code: a.code, name: a.name, type: a.type, keywords: a.keywords.join(", ") });
                    }}
                  >
                    Edit<span className="sr-only"> {a.name}</span>
                  </button>
                  {a.active && (
                    <button
                      type="button"
                      className="ml-3 text-sm font-semibold text-red-700 underline"
                      onClick={async () => {
                        await del(`/accounts/${a.id}`);
                        reload();
                      }}
                    >
                      Deactivate<span className="sr-only"> {a.name}</span>
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function DataCard({ onMessage }: { onMessage: (m: { tone: "green" | "amber"; text: string }) => void }) {
  const ids = useId();
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function reset(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await post("/data/reset", { confirm });
      setConfirm("");
      onMessage({ tone: "amber", text: "All financial data, uploaded files, usage records and audit history were deleted." });
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <Card title="Your data" className="xl:col-span-2">
      <p className="text-sm text-slate-700">
        Download everything LedgerPilot stores (JSON), or permanently delete it. Deletion removes transactions, documents,
        uploaded files, AI usage and the audit trail; the chart of accounts is kept.
      </p>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <a className="btn-secondary" href="/api/data/export" download>
          Export all data (JSON)
        </a>
        <form onSubmit={reset} className="flex flex-wrap items-end gap-2">
          <div>
            <label className="label" htmlFor={`${ids}-confirm`}>
              Type <strong>DELETE ALL DATA</strong> to confirm
            </label>
            <input id={`${ids}-confirm`} className="input w-56" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="off" />
          </div>
          <button type="submit" className="btn-danger" disabled={confirm !== "DELETE ALL DATA"}>
            Delete all data
          </button>
        </form>
      </div>
      {error && <ErrorBanner message={error} />}
    </Card>
  );
}
