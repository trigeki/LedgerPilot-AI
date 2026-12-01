"""Deterministic duplicate and inconsistent-amount detection.

Duplicates are *flagged for review*, never deleted: two identical coffees on
the same day can be legitimate.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Document, Transaction
from app.services.audit import log_event
from app.services.review import open_review
from app.services.text_utils import normalize_vendor, similarity


def duplicate_score(a: Transaction, b: Transaction, window_days: int) -> float:
    """0..1 likelihood that b duplicates a. Requires identical amounts."""
    if a.amount_cents != b.amount_cents:
        return 0.0
    days = abs((a.date - b.date).days)
    if days > window_days:
        return 0.0
    if a.reference and b.reference and a.reference == b.reference:
        return 1.0
    date_score = 1 - days / (window_days + 1)
    text_score = max(similarity(a.description, b.description), similarity(a.vendor, b.vendor))
    if text_score < 0.5:
        return round(0.4 * date_score, 3)  # same amount, unrelated payee: not a duplicate
    return round(0.4 + 0.3 * date_score + 0.3 * text_score, 3)


def find_transaction_duplicates(db: Session, candidates: Sequence[Transaction]) -> list[tuple[int, int, float]]:
    """Compare each candidate against earlier transactions. Returns (dup_id, original_id, score)."""
    s = get_settings()
    found: list[tuple[int, int, float]] = []
    for t in sorted(candidates, key=lambda x: x.id):
        lo, hi = t.date - timedelta(days=s.duplicate_window_days), t.date + timedelta(days=s.duplicate_window_days)
        pool = db.scalars(select(Transaction).where(
            Transaction.id < t.id, Transaction.amount_cents == t.amount_cents,
            Transaction.date >= lo, Transaction.date <= hi, Transaction.status != "rejected",
            Transaction.duplicate_of_id.is_(None)))
        best: tuple[float, Transaction | None] = (0.0, None)
        for other in pool:
            sc = duplicate_score(other, t, s.duplicate_window_days)
            if sc > best[0]:
                best = (sc, other)
        if best[1] is not None and best[0] >= s.duplicate_score_threshold:
            t.duplicate_of_id = best[1].id
            t.duplicate_score = best[0]
            found.append((t.id, best[1].id, best[0]))
    return found


def flag_transaction_duplicates(db: Session, candidates: Sequence[Transaction]) -> int:
    found = find_transaction_duplicates(db, candidates)
    by_id = {t.id: t for t in candidates}
    for dup_id, orig_id, score in found:
        t = by_id[dup_id]
        t.status = "needs_review"
        t.account_id = None
        t.review_reasons = sorted(set(t.review_reasons or []) | {"possible_duplicate"})
        open_review(db, "transaction", dup_id, ["possible_duplicate"])
        log_event(db, actor="system", event_type="duplicate.flagged", entity_type="transaction",
                  entity_id=dup_id, payload={"duplicate_of": orig_id, "score": score})
    db.flush()
    return len(found)


def check_document_duplicate(db: Session, doc: Document) -> list[str]:
    """Return review reasons if the document duplicates or conflicts with an earlier one."""
    reasons: list[str] = []
    same_file = db.scalar(select(Document).where(Document.sha256 == doc.sha256, Document.id != doc.id)
                          .order_by(Document.id).limit(1))
    if same_file:
        doc.duplicate_of_id = same_file.id
        reasons.append("duplicate_document")
    elif doc.invoice_number:
        for other in db.scalars(select(Document).where(Document.invoice_number == doc.invoice_number,
                                                       Document.id != doc.id).order_by(Document.id)):
            if similarity(other.vendor, doc.vendor) < 0.6 and normalize_vendor(other.vendor):
                continue  # same number from a different vendor is fine
            doc.duplicate_of_id = other.id
            reasons.append("duplicate_document" if other.total_cents == doc.total_cents
                           else "inconsistent_amount")
            break
    if reasons:
        log_event(db, actor="system", event_type="duplicate.document_flagged", entity_type="document",
                  entity_id=doc.id, payload={"duplicate_of": doc.duplicate_of_id, "reasons": reasons})
    return reasons
