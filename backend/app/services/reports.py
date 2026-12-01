"""Financial reports — computed exclusively from stored integer cents.

No AI output is read here except the *account assignment* that a policy or a
human has approved. Transactions still awaiting review are excluded from the
P&L and disclosed separately so totals are never silently incomplete.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import POSTED_STATUSES, Account, AIUsage, Document, ReviewItem, Transaction

PNL_TYPES = ("revenue", "cogs", "expense")


def _posted(start: date | None, end: date | None):
    q = (select(Transaction, Account).join(Account, Transaction.account_id == Account.id)
         .where(Transaction.status.in_(POSTED_STATUSES), Account.type.in_(PNL_TYPES)))
    if start:
        q = q.where(Transaction.date >= start)
    if end:
        q = q.where(Transaction.date <= end)
    return q


def profit_and_loss(db: Session, start: date | None = None, end: date | None = None) -> dict:
    sections: dict[str, dict[str, dict]] = {t: {} for t in PNL_TYPES}
    for txn, acc in db.execute(_posted(start, end)):
        row = sections[acc.type].setdefault(acc.code, {"code": acc.code, "name": acc.name, "total_cents": 0,
                                                       "transaction_count": 0})
        # Revenue is shown as inflow; costs are shown as positive outflow.
        row["total_cents"] += txn.amount_cents if acc.type == "revenue" else -txn.amount_cents
        row["transaction_count"] += 1
    totals = {t: sum(r["total_cents"] for r in sections[t].values()) for t in PNL_TYPES}
    pending_q = select(func.count(), func.coalesce(func.sum(func.abs(Transaction.amount_cents)), 0)).where(
        Transaction.status == "needs_review")
    if start:
        pending_q = pending_q.where(Transaction.date >= start)
    if end:
        pending_q = pending_q.where(Transaction.date <= end)
    pending_count, pending_amount = db.execute(pending_q).one()
    gross = totals["revenue"] - totals["cogs"]
    return {
        "period": {"start": start.isoformat() if start else None, "end": end.isoformat() if end else None},
        "currency": "USD",
        "revenue": sorted(sections["revenue"].values(), key=lambda r: r["code"]),
        "cogs": sorted(sections["cogs"].values(), key=lambda r: r["code"]),
        "expenses": sorted(sections["expense"].values(), key=lambda r: r["code"]),
        "total_revenue_cents": totals["revenue"],
        "total_cogs_cents": totals["cogs"],
        "gross_profit_cents": gross,
        "total_expenses_cents": totals["expense"],
        "net_income_cents": gross - totals["expense"],
        "excluded_pending_review": {"count": pending_count, "absolute_amount_cents": int(pending_amount)},
        "basis": "cash",
    }


def dashboard(db: Session) -> dict:
    pnl = profit_and_loss(db)
    monthly: dict[str, dict[str, int]] = defaultdict(lambda: {"revenue_cents": 0, "expenses_cents": 0})
    for txn, acc in db.execute(_posted(None, None)):
        m = monthly[txn.date.strftime("%Y-%m")]
        if acc.type == "revenue":
            m["revenue_cents"] += txn.amount_cents
        else:
            m["expenses_cents"] += -txn.amount_cents
    status_counts = dict(db.execute(select(Transaction.status, func.count()).group_by(Transaction.status)).all())
    usage = db.execute(select(func.count(), func.coalesce(func.sum(AIUsage.input_tokens), 0),
                              func.coalesce(func.sum(AIUsage.output_tokens), 0),
                              func.coalesce(func.avg(AIUsage.latency_ms), 0),
                              func.sum(AIUsage.cost_usd))).one()
    expenses = sorted(pnl["expenses"] + pnl["cogs"], key=lambda r: -r["total_cents"])[:6]
    return {
        "revenue_cents": pnl["total_revenue_cents"],
        "expenses_cents": pnl["total_cogs_cents"] + pnl["total_expenses_cents"],
        "net_income_cents": pnl["net_income_cents"],
        "transaction_count": sum(status_counts.values()),
        "transactions_by_status": status_counts,
        "open_review_items": db.scalar(select(func.count()).select_from(ReviewItem)
                                       .where(ReviewItem.status == "open")),
        "document_count": db.scalar(select(func.count()).select_from(Document)),
        "pending_review": pnl["excluded_pending_review"],
        "monthly": [{"month": k, **v} for k, v in sorted(monthly.items())],
        "top_expense_accounts": expenses,
        "ai_usage": {"calls": usage[0], "input_tokens": int(usage[1]), "output_tokens": int(usage[2]),
                     "avg_latency_ms": round(float(usage[3]), 2),
                     "cost_usd": None if usage[4] is None else round(float(usage[4]), 6)},
    }
