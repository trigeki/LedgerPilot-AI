// Display-only formatting. Amounts arrive as integer cents computed by the
// backend; the UI never performs authoritative arithmetic on them.

const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

export function formatCents(cents: number | null | undefined, currency = "USD"): string {
  if (cents === null || cents === undefined) return "—";
  const fmt = currency === "USD" ? usd : new Intl.NumberFormat("en-US", { style: "currency", currency });
  return fmt.format(cents / 100);
}

export function formatPercent(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined) return "—";
  return `${(value * 100).toFixed(digits)}%`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  if (!y || !m || !d) return iso;
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
}

export type ConfidenceLevel = "high" | "medium" | "low" | "none";

export function confidenceLevel(conf: number | null | undefined, threshold = 0.8): ConfidenceLevel {
  if (conf === null || conf === undefined) return "none";
  if (conf >= threshold) return "high";
  if (conf >= 0.5) return "medium";
  return "low";
}

export function statusLabel(status: string): string {
  return (
    {
      auto_approved: "Auto-approved",
      needs_review: "Needs review",
      approved: "Approved",
      rejected: "Rejected",
      excluded: "Excluded",
      processed: "Processed",
      processing: "Processing",
      matched: "Matched",
      confirmed: "Confirmed",
      unresolved: "Unresolved",
    }[status] ?? status.replace(/_/g, " ")
  );
}
