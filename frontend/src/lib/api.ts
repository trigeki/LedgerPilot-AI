// Thin typed client for the FastAPI backend (proxied at /api by next.config.ts).

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function detailToMessage(detail: unknown, status: number): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => (d && typeof d === "object" && "msg" in d ? String((d as { msg: unknown }).msg) : String(d)))
      .join("; ");
  }
  return `Request failed (HTTP ${status})`;
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      ...init,
      headers: init?.body instanceof FormData ? init.headers : { "Content-Type": "application/json", ...init?.headers },
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "Cannot reach the LedgerPilot API. Is the backend running?");
  }
  if (!res.ok) {
    let message = `Request failed (HTTP ${res.status})`;
    try {
      const body = await res.json();
      message = detailToMessage(body?.detail, res.status);
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, message);
  }
  return (await res.json()) as T;
}

export const post = <T,>(path: string, body?: unknown) =>
  api<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export const put = <T,>(path: string, body: unknown) => api<T>(path, { method: "PUT", body: JSON.stringify(body) });

export const del = <T,>(path: string) => api<T>(path, { method: "DELETE" });

// ---------------------------------------------------------------- types
export type AccountType = "revenue" | "cogs" | "expense" | "asset" | "liability" | "equity";

export interface Account {
  id: number;
  code: string;
  name: string;
  type: AccountType;
  description: string;
  keywords: string[];
  active: boolean;
}

export interface Reason {
  code: string;
  label: string;
}

export interface Transaction {
  id: number;
  source: string;
  date: string;
  description: string;
  vendor: string | null;
  amount_cents: number;
  account: Account | null;
  suggested_account: Account | null;
  confidence: number | null;
  explanation: string;
  categorized_by: string | null;
  ai_provider: string | null;
  ai_model: string | null;
  status: string;
  review_reasons: Reason[];
  injection_flags: string[];
  duplicate_of_id: number | null;
  duplicate_score: number | null;
}

export interface ValidationIssue {
  code: string;
  severity: "error" | "warning";
  message: string;
}

export interface DocumentRecord {
  id: number;
  filename: string;
  mime_type: string;
  doc_type: string;
  direction: string;
  status: string;
  vendor: string | null;
  date: string | null;
  invoice_number: string | null;
  currency: string;
  subtotal_cents: number | null;
  tax_cents: number | null;
  total_cents: number | null;
  computed_line_total_cents: number | null;
  suggested_account: Account | null;
  confidence: number | null;
  explanation: string;
  validation_issues: ValidationIssue[];
  injection_flags: string[];
  ai_provider: string | null;
  ai_model: string | null;
  duplicate_of_id: number | null;
  posted_transaction_id: number | null;
  line_items: { description: string; quantity: string; unit_price_cents: number | null; amount_cents: number }[];
  source_text?: string;
}

export interface ReviewItem {
  id: number;
  entity_type: "transaction" | "document";
  entity_id: number;
  reasons: Reason[];
  created_at: string;
  entity: Transaction | DocumentRecord;
}

export interface Dashboard {
  revenue_cents: number;
  expenses_cents: number;
  net_income_cents: number;
  transaction_count: number;
  transactions_by_status: Record<string, number>;
  open_review_items: number;
  document_count: number;
  pending_review: { count: number; absolute_amount_cents: number };
  monthly: { month: string; revenue_cents: number; expenses_cents: number }[];
  top_expense_accounts: { code: string; name: string; total_cents: number; transaction_count: number }[];
  ai_usage: { calls: number; input_tokens: number; output_tokens: number; avg_latency_ms: number; cost_usd: number | null };
}

export interface PnlRow {
  code: string;
  name: string;
  total_cents: number;
  transaction_count: number;
}

export interface Pnl {
  period: { start: string | null; end: string | null };
  revenue: PnlRow[];
  cogs: PnlRow[];
  expenses: PnlRow[];
  total_revenue_cents: number;
  total_cogs_cents: number;
  gross_profit_cents: number;
  total_expenses_cents: number;
  net_income_cents: number;
  excluded_pending_review: { count: number; absolute_amount_cents: number };
  basis: string;
}

export interface ReconTxn {
  id: number;
  date: string;
  description: string;
  vendor: string | null;
  amount_cents: number;
}

export interface ReconDoc {
  id: number;
  filename: string;
  vendor: string | null;
  invoice_number: string | null;
  date: string | null;
  total_cents: number;
  direction: string;
}

export interface ReconMatch {
  match_id: number;
  status: string;
  score: number;
  reasons: string[];
  amount_difference_cents: number;
  transaction: ReconTxn;
  document: ReconDoc;
}

export interface ReconReport {
  summary: {
    bank_transactions: number;
    documents: number;
    matched: number;
    unresolved: number;
    unmatched_transactions: number;
    unmatched_documents: number;
    matched_amount_cents: number;
    unmatched_transaction_amount_cents: number;
  };
  matched: ReconMatch[];
  unresolved: ReconMatch[];
  unmatched_transactions: ReconTxn[];
  unmatched_documents: ReconDoc[];
}

export interface AuditEvent {
  id: number;
  ts: string;
  actor: string;
  event_type: string;
  entity_type: string | null;
  entity_id: number | null;
  payload: Record<string, unknown>;
  hash: string;
}

export interface AiStatus {
  provider: string;
  model: string;
  configured: boolean;
  error: string | null;
  review_confidence_threshold: number;
  cost_tracking_enabled: boolean;
  max_upload_mb: number;
}

export interface AiUsage {
  tokens_estimated: boolean;
  by_operation: {
    provider: string;
    model: string;
    operation: string;
    calls: number;
    items: number;
    input_tokens: number;
    output_tokens: number;
    avg_latency_ms: number;
    max_latency_ms: number;
    cost_usd: number | null;
    failures: number;
  }[];
}
