from __future__ import annotations

from sqlalchemy.orm import Session

from app.ai.service import AIService
from app.models import ImportBatch, Transaction
from app.services import files
from app.services.audit import log_event
from app.services.bank_csv import parse_bank_csv
from app.services.categorization import categorize_transactions
from app.services.duplicates import flag_transaction_duplicates
from app.services.text_utils import display_vendor


def import_bank_csv(db: Session, *, data: bytes, text: str, filename: str, source: str = "bank_csv",
                    ai: AIService | None = None) -> tuple[ImportBatch, list[Transaction], dict]:
    parsed = parse_bank_csv(text)
    batch = ImportBatch(filename=files.safe_filename(filename), sha256=files.sha256(data),
                        rows_total=parsed.total_rows, rows_imported=len(parsed.rows),
                        rows_failed=len(parsed.errors), errors=parsed.errors[:500])
    db.add(batch)
    db.flush()
    txns = []
    for row in parsed.rows:
        t = Transaction(source=source, import_batch_id=batch.id, date=row.date, description=row.description,
                        vendor=row.vendor or display_vendor(row.description), reference=row.reference,
                        amount_cents=row.amount_cents, status="needs_review", review_reasons=[])
        db.add(t)
        txns.append(t)
    db.flush()
    log_event(db, actor="system", event_type="import.bank_csv", entity_type="import_batch", entity_id=batch.id,
              payload={"filename": batch.filename, "rows_total": batch.rows_total,
                       "rows_imported": batch.rows_imported, "rows_failed": batch.rows_failed})
    dups = flag_transaction_duplicates(db, txns)
    stats = categorize_transactions(db, txns, ai=ai)
    stats["duplicates_flagged"] = dups
    return batch, txns, stats
