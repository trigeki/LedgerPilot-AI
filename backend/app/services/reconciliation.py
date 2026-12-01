"""Bank transaction <-> document matching (fully deterministic).

Statuses:
* **matched**    – exact amount, plausible date/vendor, unambiguous best match.
* **unresolved** – a likely pair exists but the amount differs slightly
                   (fees, FX, partial payment) or several candidates tie.
* **unmatched**  – no plausible counterpart.
Human decisions (`confirmed` / `rejected`) are preserved across re-runs.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Document, ReconciliationMatch, Transaction
from app.services.audit import log_event
from app.services.text_utils import best_similarity, normalize_vendor

BANK_SOURCES = ("bank_csv", "demo")


@dataclass
class Candidate:
    txn: Transaction
    doc: Document
    score: float
    amount_diff: int
    reasons: list[str] = field(default_factory=list)


def score_pair(txn: Transaction, doc: Document, window_days: int) -> Candidate | None:
    if doc.total_cents is None or doc.total_cents <= 0:
        return None
    if (doc.currency or "USD") != (txn.currency or "USD"):
        return None  # never compare amounts across currencies
    if (doc.direction == "expense") != (txn.amount_cents < 0):
        return None
    bank = abs(txn.amount_cents)
    diff = bank - doc.total_cents
    tolerance = max(500, doc.total_cents * 2 // 100)  # $5 or 2%
    if diff == 0:
        amount_score, reasons = 1.0, ["exact amount"]
    elif abs(diff) <= tolerance:
        amount_score, reasons = 0.5, [f"amount differs by {diff / 100:+.2f}"]
    else:
        return None
    if doc.doc_date:
        delta = (txn.date - doc.doc_date).days
        if delta < -3 or delta > window_days:
            return None
        date_score = 1 - abs(delta) / (window_days + 1)
        reasons.append(f"{delta:+d} days from document date")
    else:
        date_score = 0.5
        reasons.append("document has no date")
    vendor_score = best_similarity(doc.vendor, txn.vendor, txn.description)
    if doc.invoice_number and normalize_vendor(doc.invoice_number) in normalize_vendor(txn.description):
        vendor_score = 1.0
        reasons.append("invoice number in bank memo")
    else:
        reasons.append(f"vendor similarity {vendor_score:.2f}")
    score = round(0.5 * amount_score + 0.2 * date_score + 0.3 * vendor_score, 3)
    if score < 0.55:
        return None
    return Candidate(txn, doc, score, diff, reasons)


def run_reconciliation(db: Session) -> dict:
    window = get_settings().reconciliation_date_window_days
    db.execute(delete(ReconciliationMatch).where(ReconciliationMatch.status.in_(("matched", "unresolved"))))
    kept = list(db.scalars(select(ReconciliationMatch)))
    confirmed = [m for m in kept if m.status == "confirmed"]
    rejected_pairs = {(m.transaction_id, m.document_id) for m in kept if m.status == "rejected"}
    used_t = {m.transaction_id for m in confirmed}
    used_d = {m.document_id for m in confirmed}

    txns = list(db.scalars(select(Transaction).where(Transaction.source.in_(BANK_SOURCES),
                                                     Transaction.status.not_in(("rejected", "excluded")),
                                                     Transaction.duplicate_of_id.is_(None))))
    docs = list(db.scalars(select(Document).where(Document.total_cents.is_not(None),
                                                  Document.duplicate_of_id.is_(None),
                                                  Document.status != "rejected")))
    cands: list[Candidate] = []
    for t in txns:
        if t.id in used_t:
            continue
        for d in docs:
            if d.id in used_d or (t.id, d.id) in rejected_pairs:
                continue
            c = score_pair(t, d, window)
            if c:
                cands.append(c)
    cands.sort(key=lambda c: (-c.score, c.txn.id, c.doc.id))
    by_txn: dict[int, list[Candidate]] = {}
    by_doc: dict[int, list[Candidate]] = {}
    for c in cands:
        by_txn.setdefault(c.txn.id, []).append(c)
        by_doc.setdefault(c.doc.id, []).append(c)

    created = 0
    for c in cands:
        if c.txn.id in used_t or c.doc.id in used_d:
            continue
        rivals = [o for o in by_txn[c.txn.id] + by_doc[c.doc.id]
                  if o is not c and o.txn.id not in used_t and o.doc.id not in used_d]
        ambiguous = any(c.score - o.score < 0.05 for o in rivals)
        status = "matched" if (c.amount_diff == 0 and c.score >= 0.75 and not ambiguous) else "unresolved"
        reasons = c.reasons + (["multiple similar candidates"] if ambiguous else [])
        db.add(ReconciliationMatch(transaction_id=c.txn.id, document_id=c.doc.id, score=c.score,
                                   status=status, reasons=reasons, amount_difference_cents=c.amount_diff))
        used_t.add(c.txn.id)
        used_d.add(c.doc.id)
        created += 1
    db.flush()
    report = reconciliation_report(db)
    log_event(db, actor="system", event_type="reconciliation.run", payload=report["summary"])
    return report


def reconciliation_report(db: Session) -> dict:
    txns = {t.id: t for t in db.scalars(select(Transaction).where(Transaction.source.in_(BANK_SOURCES),
                                                                  Transaction.status.not_in(("rejected", "excluded")),
                                                                  Transaction.duplicate_of_id.is_(None)))}
    docs = {d.id: d for d in db.scalars(select(Document).where(Document.total_cents.is_not(None),
                                                               Document.duplicate_of_id.is_(None),
                                                               Document.status != "rejected"))}
    matches = [m for m in db.scalars(select(ReconciliationMatch).order_by(ReconciliationMatch.id))
               if m.status != "rejected" and m.transaction_id in txns and m.document_id in docs]

    def txn_view(t: Transaction) -> dict:
        return {"id": t.id, "date": t.date.isoformat(), "description": t.description, "vendor": t.vendor,
                "amount_cents": t.amount_cents}

    def doc_view(d: Document) -> dict:
        return {"id": d.id, "filename": d.filename, "vendor": d.vendor, "invoice_number": d.invoice_number,
                "date": d.doc_date.isoformat() if d.doc_date else None, "total_cents": d.total_cents,
                "direction": d.direction}

    matched, unresolved = [], []
    for m in matches:
        row = {"match_id": m.id, "status": m.status, "score": m.score, "reasons": m.reasons,
               "amount_difference_cents": m.amount_difference_cents,
               "transaction": txn_view(txns[m.transaction_id]), "document": doc_view(docs[m.document_id])}
        (matched if m.status in ("matched", "confirmed") else unresolved).append(row)
    mt = {m.transaction_id for m in matches}
    md = {m.document_id for m in matches}
    unmatched_t = [txn_view(t) for tid, t in sorted(txns.items()) if tid not in mt]
    unmatched_d = [doc_view(d) for did, d in sorted(docs.items()) if did not in md]
    return {
        "summary": {
            "bank_transactions": len(txns),
            "documents": len(docs),
            "matched": len(matched),
            "unresolved": len(unresolved),
            "unmatched_transactions": len(unmatched_t),
            "unmatched_documents": len(unmatched_d),
            "matched_amount_cents": sum(abs(r["transaction"]["amount_cents"]) for r in matched),
            "unmatched_transaction_amount_cents": sum(abs(t["amount_cents"]) for t in unmatched_t),
        },
        "matched": matched,
        "unresolved": unresolved,
        "unmatched_transactions": unmatched_t,
        "unmatched_documents": unmatched_d,
    }
