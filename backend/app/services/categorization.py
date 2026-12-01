"""Transaction categorisation pipeline.

Order of precedence:
1. **Reviewer memory** (deterministic): if a human has approved/corrected this
   vendor before, reuse that account.
2. **AI suggestion** (provider abstraction), schema-validated.
3. **Policy** (deterministic): allowlist check, injection override, confidence
   threshold -> auto-approve or route to the review queue.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.guard import scan
from app.ai.service import AIService
from app.config import get_settings
from app.models import Account, Transaction
from app.money import fmt_cents
from app.services.audit import log_event
from app.services.chart_of_accounts import UNCATEGORIZED_CODE, active_accounts
from app.services.review import open_review
from app.services.text_utils import normalize_vendor


@dataclass
class Decision:
    status: str
    confidence: float
    reasons: list[str]


def decide(*, confidence: float | None, account_code: str | None, valid_codes: set[str],
           injection_flags: Sequence[str], threshold: float, extra_reasons: Sequence[str] = ()
           ) -> Decision:
    """Pure policy function. Never auto-approves without a valid, confident, clean result."""
    reasons = list(extra_reasons)
    conf = confidence if confidence is not None else 0.0
    if account_code is None:
        reasons.append("ai_unavailable")
        conf = 0.0
    elif account_code not in valid_codes:
        reasons.append("invalid_account")
        conf = 0.0
    elif account_code == UNCATEGORIZED_CODE:
        reasons.append("uncategorized")
    if injection_flags:
        reasons.append("injection_suspected")
        conf = min(conf, 0.3)
    if conf < threshold and not {"ai_unavailable", "invalid_account"} & set(reasons):
        reasons.append("low_confidence")
    reasons = sorted(set(reasons))
    return Decision("needs_review" if reasons else "auto_approved", round(conf, 3), reasons)


def account_payload(accounts: Sequence[Account]) -> list[dict]:
    return [{"code": a.code, "name": a.name, "type": a.type, "description": a.description,
             "keywords": a.keywords} for a in accounts]


def reviewer_memory(db: Session) -> dict[str, tuple[int, int]]:
    """vendor key -> (account_id, times confirmed by a human)."""
    rows = db.execute(select(Transaction.vendor, Transaction.description, Transaction.account_id)
                      .where(Transaction.categorized_by == "user", Transaction.account_id.is_not(None),
                             Transaction.status == "approved"))
    counts: dict[str, Counter] = {}
    for vendor, desc, acc in rows:
        key = normalize_vendor(vendor or desc)
        if key:
            counts.setdefault(key, Counter())[acc] += 1
    return {k: c.most_common(1)[0] for k, c in counts.items()}


def categorize_transactions(db: Session, txns: Sequence[Transaction], ai: AIService | None = None) -> dict:
    settings = get_settings()
    ai = ai or AIService()
    accounts = active_accounts(db)
    by_code = {a.code: a for a in accounts}
    by_id = {a.id: a for a in accounts}
    valid = set(by_code)
    memory = reviewer_memory(db)
    stats = Counter()

    pending: list[Transaction] = []
    for t in txns:
        t.injection_flags = scan(f"{t.description} {t.vendor or ''}")
        key = normalize_vendor(t.vendor or t.description)
        mem = memory.get(key)
        if mem and mem[0] in by_id and not t.injection_flags:
            acc = by_id[mem[0]]
            _apply(db, t, acc.code, 0.97, f"A reviewer previously assigned this vendor to {acc.name} "
                   f"({mem[1]} time{'s' if mem[1] != 1 else ''}).", "rule", "rules", "reviewer-memory",
                   valid, settings.review_confidence_threshold, by_code)
            stats["rule"] += 1
        else:
            pending.append(t)

    size = settings.ai_categorize_batch_size
    for start in range(0, len(pending), size):
        batch = pending[start:start + size]
        payload = [{"ref": f"t{t.id}", "date": t.date.isoformat(), "description": t.description,
                    "vendor": t.vendor, "amount": fmt_cents(t.amount_cents), "amount_cents": t.amount_cents}
                   for t in batch]
        outcome = ai.categorize(db, transactions=payload, accounts=account_payload(accounts))
        results = {r.transaction_ref: r for r in (outcome.result.results if outcome.ok else [])}
        for t in batch:
            r = results.get(f"t{t.id}")
            if r is None:
                why = f"AI categorisation unavailable: {outcome.error or 'no result returned for this item'}"
                _apply(db, t, None, None, why, "ai", outcome.provider, outcome.model, valid,
                       settings.review_confidence_threshold, by_code)
                stats["ai_failed"] += 1
            else:
                _apply(db, t, r.account_code, r.confidence, r.explanation, "ai", outcome.provider,
                       outcome.model, valid, settings.review_confidence_threshold, by_code)
                stats["ai"] += 1
        log_event(db, actor="ai", event_type="ai.categorize_batch",
                  payload={"provider": outcome.provider, "model": outcome.model, "items": len(batch),
                           "ok": outcome.ok, "error": outcome.error, "latency_ms": outcome.latency_ms,
                           "input_tokens": outcome.input_tokens, "output_tokens": outcome.output_tokens,
                           "cost_usd": outcome.cost_usd, "prompt_version": outcome.prompt_version})
    stats["needs_review"] = sum(1 for t in txns if t.status == "needs_review")
    return dict(stats)


def _apply(db: Session, t: Transaction, code: str | None, conf: float | None, explanation: str,
           by: str, provider: str, model: str, valid: set[str], threshold: float,
           by_code: dict[str, Account]) -> None:
    extra = ["possible_duplicate"] if t.duplicate_of_id else []
    d = decide(confidence=conf, account_code=code, valid_codes=valid, injection_flags=t.injection_flags,
               threshold=threshold, extra_reasons=extra)
    acc = by_code.get(code) if code in valid else None
    t.suggested_account_id = acc.id if acc else None
    t.account_id = acc.id if (acc and d.status == "auto_approved") else None
    t.confidence = d.confidence
    if code is not None and code not in valid:
        explanation = f"[Rejected: account '{code[:20]}' is not in the chart of accounts] {explanation}"
    t.explanation = explanation[:1000]
    t.categorized_by = by
    t.ai_provider, t.ai_model = provider, model
    t.status = d.status
    t.review_reasons = d.reasons
    db.flush()
    log_event(db, actor="ai" if by == "ai" else "system", event_type="transaction.categorized",
              entity_type="transaction", entity_id=t.id,
              payload={"suggested_account": code, "confidence": d.confidence, "status": d.status,
                       "reasons": d.reasons, "explanation": t.explanation, "by": by,
                       "injection_flags": t.injection_flags})
    if d.status == "needs_review":
        open_review(db, "transaction", t.id, d.reasons)
