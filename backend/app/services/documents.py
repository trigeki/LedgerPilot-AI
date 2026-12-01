"""Receipt / invoice processing pipeline:

    bytes -> sniff -> text -> injection scan -> AI extraction (schema-validated)
          -> deterministic validation -> duplicate check -> policy -> review queue
"""

from __future__ import annotations

import base64

from sqlalchemy.orm import Session

from app.ai.guard import scan
from app.ai.service import AIService
from app.config import get_settings
from app.models import Document, LineItem
from app.services import files
from app.services.audit import log_event
from app.services.categorization import account_payload, decide
from app.services.chart_of_accounts import active_accounts
from app.services.duplicates import check_document_duplicate
from app.services.review import open_review
from app.services.validation import validate_extraction


def process_document(db: Session, *, data: bytes, filename: str, sniffed: files.SniffedFile,
                     ai: AIService | None = None, business_name: str | None = None) -> Document:
    settings = get_settings()
    ai = ai or AIService()
    stored = files.store(data, settings.upload_dir, sniffed.mime)
    text = (sniffed.text or "").strip()
    doc = Document(filename=files.safe_filename(filename), stored_name=stored, mime_type=sniffed.mime,
                   sha256=files.sha256(data), size_bytes=len(data), source_text=text[:settings.max_document_chars],
                   status="processing")
    db.add(doc)
    db.flush()
    log_event(db, actor="system", event_type="document.uploaded", entity_type="document", entity_id=doc.id,
              payload={"filename": doc.filename, "mime": doc.mime_type, "size": doc.size_bytes,
                       "sha256": doc.sha256})

    accounts = active_accounts(db)
    doc.injection_flags = scan(text)
    image_b64 = base64.b64encode(data).decode() if sniffed.kind == "image" else None
    outcome = ai.extract_document(db, text=text, accounts=account_payload(accounts), image_b64=image_b64,
                                  image_mime=sniffed.mime if image_b64 else None, business_name=business_name)
    doc.ai_provider, doc.ai_model = outcome.provider, outcome.model
    log_event(db, actor="ai", event_type="ai.extract_document", entity_type="document", entity_id=doc.id,
              payload={"ok": outcome.ok, "error": outcome.error, "latency_ms": outcome.latency_ms,
                       "input_tokens": outcome.input_tokens, "output_tokens": outcome.output_tokens,
                       "cost_usd": outcome.cost_usd, "prompt_version": outcome.prompt_version,
                       "result": outcome.result.model_dump() if outcome.result else None})

    if not outcome.ok:
        doc.status = "needs_review"
        doc.explanation = f"AI extraction failed: {outcome.error}"
        doc.validation_issues = [{"code": "ai_unavailable", "severity": "error", "message": doc.explanation}]
        reasons = ["ai_unavailable"] + (["injection_suspected"] if doc.injection_flags else [])
        open_review(db, "document", doc.id, reasons)
        db.flush()
        return doc

    ext = outcome.result
    v = validate_extraction(ext, text, verify_against_source=bool(text))
    doc.doc_type, doc.direction = ext.document_type, ext.direction
    doc.vendor, doc.doc_date, doc.invoice_number, doc.currency = v.vendor, v.doc_date, v.invoice_number, v.currency
    doc.subtotal_cents, doc.tax_cents, doc.total_cents = v.subtotal_cents, v.tax_cents, v.total_cents
    doc.computed_line_total_cents = v.computed_line_total_cents
    doc.validation_issues = v.issues
    doc.line_items = [LineItem(**li) for li in v.line_items]
    if ext.suspicious_content and "model_reported_suspicious" not in doc.injection_flags:
        doc.injection_flags = [*doc.injection_flags, "model_reported_suspicious"]

    by_code = {a.code: a for a in accounts}
    extra: list[str] = []
    if v.has_errors:
        extra.append("unverifiable_source" if any(i["code"] == "unverifiable_source" for i in v.issues)
                     else "validation_failed")
    extra += check_document_duplicate(db, doc)
    d = decide(confidence=ext.confidence, account_code=ext.suggested_account_code, valid_codes=set(by_code),
               injection_flags=doc.injection_flags, threshold=settings.review_confidence_threshold,
               extra_reasons=extra)
    acc = by_code.get(ext.suggested_account_code or "")
    doc.suggested_account_id = acc.id if acc else None
    doc.confidence = d.confidence
    doc.explanation = ext.explanation
    doc.status = "processed" if d.status == "auto_approved" else "needs_review"
    db.flush()
    log_event(db, actor="system", event_type="document.validated", entity_type="document", entity_id=doc.id,
              payload={"status": doc.status, "reasons": d.reasons, "issues": v.issues,
                       "injection_flags": doc.injection_flags, "total_cents": doc.total_cents})
    if d.reasons:
        open_review(db, "document", doc.id, d.reasons)
    return doc
