"use client";

import Link from "next/link";
import { useId, useRef, useState } from "react";

import { Badge, Card, ConfidenceBadge, ErrorBanner, Notice, PageHeader, StatusBadge } from "@/components/ui";
import { api, type DocumentRecord } from "@/lib/api";
import { formatCents } from "@/lib/format";

type UploadResult =
  | {
      type: "bank_csv";
      import_batch: { filename: string; rows_total: number; rows_imported: number; rows_failed: number; errors: { row: number; error: string }[] };
      stats: Record<string, number>;
    }
  | { type: "document"; document: DocumentRecord };

const ACCEPT = ".csv,.pdf,.txt,.png,.jpg,.jpeg,.webp";

export function UploadView() {
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [results, setResults] = useState<{ name: string; result?: UploadResult; error?: string }[]>([]);
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);

  async function uploadFiles(files: FileList | File[]) {
    setBusy(true);
    for (const file of Array.from(files)) {
      const form = new FormData();
      form.append("file", file);
      try {
        const result = await api<UploadResult>("/uploads", { method: "POST", body: form });
        setResults((r) => [{ name: file.name, result }, ...r]);
      } catch (e) {
        setResults((r) => [{ name: file.name, error: (e as Error).message }, ...r]);
      }
    }
    setBusy(false);
    if (inputRef.current) inputRef.current.value = "";
  }

  return (
    <>
      <PageHeader
        title="Upload"
        description="Bank statements (CSV) are imported and categorised. Receipts and invoices (PDF, TXT, PNG, JPG) are read by the AI provider, then every extracted amount is checked against the document by deterministic code."
      />
      <Notice>
        Only upload documents you are authorised to process. Files are stored locally on this server. When a cloud AI
        provider is configured, document text (and images) are sent to that provider for extraction — see the{" "}
        <Link className="font-semibold underline" href="/about">Privacy &amp; AI notice</Link>.
      </Notice>
      <Card>
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            if (e.dataTransfer.files.length) void uploadFiles(e.dataTransfer.files);
          }}
          className={`flex flex-col items-center justify-center rounded-lg border-2 border-dashed p-10 text-center ${
            dragging ? "border-indigo-600 bg-indigo-50" : "border-slate-300"
          }`}
        >
          <p className="text-sm text-slate-700">Drag and drop files here, or</p>
          <label htmlFor={inputId} className="btn-primary mt-3 cursor-pointer focus-within:outline-3 focus-within:outline-indigo-700">
            {busy ? "Uploading…" : "Choose files"}
            <input
              id={inputId}
              ref={inputRef}
              type="file"
              multiple
              accept={ACCEPT}
              className="sr-only"
              disabled={busy}
              aria-describedby={`${inputId}-hint`}
              onChange={(e) => e.target.files && void uploadFiles(e.target.files)}
            />
          </label>
          <p id={`${inputId}-hint`} className="mt-3 text-xs text-slate-600">
            CSV, PDF, TXT, PNG, JPG or WEBP. Bank CSVs need Date, Description and Amount (or Debit/Credit) columns.
            Sample files are in the repository&apos;s <code>samples/</code> folder.
          </p>
        </div>
      </Card>

      <div aria-live="polite" className="mt-6 space-y-4">
        {results.map((r, i) => (
          <Card key={`${r.name}-${i}`} title={r.name}>
            {r.error && <ErrorBanner message={r.error} />}
            {r.result?.type === "bank_csv" && (
              <div className="text-sm text-slate-800">
                <p>
                  Imported <strong>{r.result.import_batch.rows_imported}</strong> of {r.result.import_batch.rows_total} rows
                  {r.result.import_batch.rows_failed > 0 && `, ${r.result.import_batch.rows_failed} rejected`}.{" "}
                  {r.result.stats.needs_review ?? 0} need review, {r.result.stats.duplicates_flagged ?? 0} possible duplicates.
                </p>
                {r.result.import_batch.errors.length > 0 && (
                  <ul className="mt-2 list-disc pl-5 text-red-800">
                    {r.result.import_batch.errors.slice(0, 10).map((e) => (
                      <li key={e.row}>
                        Row {e.row}: {e.error}
                      </li>
                    ))}
                  </ul>
                )}
                <Link className="mt-2 inline-block font-semibold text-indigo-700 underline" href="/transactions">
                  View transactions
                </Link>
              </div>
            )}
            {r.result?.type === "document" && <DocumentSummary doc={r.result.document} />}
          </Card>
        ))}
      </div>
    </>
  );
}

function DocumentSummary({ doc }: { doc: DocumentRecord }) {
  return (
    <div className="space-y-2 text-sm text-slate-800">
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge status={doc.status} />
        <ConfidenceBadge value={doc.confidence} />
        {doc.injection_flags.length > 0 && <Badge tone="red">Possible prompt injection</Badge>}
        {doc.duplicate_of_id && <Badge tone="amber">Duplicate of document #{doc.duplicate_of_id}</Badge>}
      </div>
      <p>
        <strong>{doc.vendor ?? "Unknown vendor"}</strong> · {doc.date ?? "no date"} · {doc.invoice_number ?? "no number"} · total{" "}
        <strong>{formatCents(doc.total_cents)}</strong> · suggested account{" "}
        {doc.suggested_account ? `${doc.suggested_account.code} ${doc.suggested_account.name}` : "—"}
      </p>
      {doc.explanation && <p className="text-slate-600">AI explanation: {doc.explanation}</p>}
      {doc.validation_issues.length > 0 && (
        <ul className="list-disc pl-5">
          {doc.validation_issues.map((v) => (
            <li key={v.code} className={v.severity === "error" ? "text-red-800" : "text-amber-900"}>
              {v.message}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
