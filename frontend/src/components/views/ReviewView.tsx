"use client";

import { useState } from "react";

import { type ResolveAction, ReviewCard } from "@/components/ReviewCard";
import { EmptyState, ErrorBanner, Loading, Notice, PageHeader } from "@/components/ui";
import { type Account, type AiStatus, post, type ReviewItem } from "@/lib/api";
import { useApi } from "@/lib/useApi";

export function ReviewView() {
  const queue = useApi<{ total: number; items: ReviewItem[] }>("/review");
  const accounts = useApi<Account[]>("/accounts");
  const status = useApi<AiStatus>("/ai/status");
  const [done, setDone] = useState(0);

  async function resolve(id: number, action: ResolveAction) {
    await post(`/review/${id}/resolve`, action);
    setDone((d) => d + 1);
    queue.setData((q) => (q ? { total: q.total - 1, items: q.items.filter((i) => i.id !== id) } : q));
  }

  return (
    <>
      <PageHeader
        title="Review queue"
        description="Items land here when the AI is unsure, fails, suggests an account outside your chart, when amounts fail deterministic checks, when a duplicate is suspected, or when instruction-like text is found. Every decision is recorded in the audit trail."
        actions={
          <button type="button" className="btn-secondary" onClick={queue.reload}>
            Refresh
          </button>
        }
      />
      {done > 0 && <Notice tone="green">{done} item{done === 1 ? "" : "s"} resolved this session.</Notice>}
      {queue.error && <ErrorBanner message={queue.error} onRetry={queue.reload} />}
      {queue.loading && !queue.data && <Loading />}
      {queue.data && queue.data.items.length === 0 && (
        <EmptyState title="Nothing to review">New uploads that need a human decision will appear here.</EmptyState>
      )}
      <div className="space-y-4">
        {queue.data?.items.map((item) => (
          <ReviewCard
            key={item.id}
            item={item}
            accounts={accounts.data ?? []}
            threshold={status.data?.review_confidence_threshold}
            onResolve={resolve}
          />
        ))}
      </div>
    </>
  );
}
