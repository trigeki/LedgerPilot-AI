from __future__ import annotations

from app.models import Account, Document, Transaction
from app.services.review import REASON_LABELS


def account_out(a: Account | None) -> dict | None:
    if a is None:
        return None
    return {"id": a.id, "code": a.code, "name": a.name, "type": a.type, "description": a.description,
            "keywords": a.keywords, "active": a.active}


def reasons_out(codes: list[str] | None) -> list[dict]:
    return [{"code": c, "label": REASON_LABELS.get(c, c)} for c in (codes or [])]


def txn_out(t: Transaction, accounts: dict[int, Account]) -> dict:
    return {
        "id": t.id, "source": t.source, "date": t.date.isoformat(), "description": t.description,
        "vendor": t.vendor, "reference": t.reference, "amount_cents": t.amount_cents, "currency": t.currency,
        "account": account_out(accounts.get(t.account_id)) if t.account_id else None,
        "suggested_account": account_out(accounts.get(t.suggested_account_id)) if t.suggested_account_id else None,
        "confidence": t.confidence, "explanation": t.explanation, "categorized_by": t.categorized_by,
        "ai_provider": t.ai_provider, "ai_model": t.ai_model, "status": t.status,
        "review_reasons": reasons_out(t.review_reasons), "injection_flags": t.injection_flags or [],
        "duplicate_of_id": t.duplicate_of_id, "duplicate_score": t.duplicate_score,
        "document_id": t.document_id,
    }


def doc_out(d: Document, accounts: dict[int, Account], include_text: bool = False) -> dict:
    out = {
        "id": d.id, "filename": d.filename, "mime_type": d.mime_type, "size_bytes": d.size_bytes,
        "sha256": d.sha256, "doc_type": d.doc_type, "direction": d.direction, "status": d.status,
        "vendor": d.vendor, "date": d.doc_date.isoformat() if d.doc_date else None,
        "invoice_number": d.invoice_number, "currency": d.currency, "subtotal_cents": d.subtotal_cents,
        "tax_cents": d.tax_cents, "total_cents": d.total_cents,
        "computed_line_total_cents": d.computed_line_total_cents,
        "suggested_account": account_out(accounts.get(d.suggested_account_id)) if d.suggested_account_id else None,
        "confidence": d.confidence, "explanation": d.explanation, "validation_issues": d.validation_issues,
        "injection_flags": d.injection_flags or [], "ai_provider": d.ai_provider, "ai_model": d.ai_model,
        "duplicate_of_id": d.duplicate_of_id, "posted_transaction_id": d.posted_transaction_id,
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "line_items": [{"description": li.description, "quantity": li.quantity,
                        "unit_price_cents": li.unit_price_cents, "amount_cents": li.amount_cents}
                       for li in d.line_items],
    }
    if include_text:
        out["source_text"] = d.source_text
    return out
