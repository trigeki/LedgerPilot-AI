from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ReviewItem

REASON_LABELS = {
    "low_confidence": "AI confidence below threshold",
    "ai_unavailable": "AI service failed or returned invalid output",
    "invalid_account": "AI suggested an account outside the chart of accounts",
    "uncategorized": "No suitable account found",
    "injection_suspected": "Possible prompt-injection content detected",
    "validation_failed": "Extracted amounts failed deterministic checks",
    "unverifiable_source": "Amounts could not be verified against document text",
    "possible_duplicate": "Possible duplicate transaction",
    "duplicate_document": "Document appears to be a duplicate",
    "inconsistent_amount": "Same invoice number with a different amount",
    "reconciliation_mismatch": "Bank amount differs from matched document",
}


def open_review(db: Session, entity_type: str, entity_id: int, reasons: list[str]) -> ReviewItem:
    item = db.scalar(select(ReviewItem).where(ReviewItem.entity_type == entity_type,
                                              ReviewItem.entity_id == entity_id,
                                              ReviewItem.status == "open"))
    if item:
        item.reasons = sorted(set(item.reasons) | set(reasons))
    else:
        item = ReviewItem(entity_type=entity_type, entity_id=entity_id, reasons=sorted(set(reasons)))
        db.add(item)
    db.flush()
    return item


def close_reviews(db: Session, entity_type: str, entity_id: int, resolution: str, note: str | None) -> None:
    for item in db.scalars(select(ReviewItem).where(ReviewItem.entity_type == entity_type,
                                                    ReviewItem.entity_id == entity_id,
                                                    ReviewItem.status == "open")):
        item.status = "resolved"
        item.resolution = resolution
        item.note = note
        item.resolved_at = datetime.now(UTC)
