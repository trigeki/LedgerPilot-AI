"""Demo loading, full data export and full data deletion (user data rights)."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.demo.generator import BUSINESS, bank_csv, sample_documents
from app.models import (
    Account,
    AIUsage,
    AuditEvent,
    Document,
    ImportBatch,
    LineItem,
    ReconciliationMatch,
    ReviewItem,
    Transaction,
)
from app.services import files
from app.services.audit import log_event
from app.services.chart_of_accounts import seed_accounts
from app.services.documents import process_document
from app.services.imports import import_bank_csv
from app.services.reconciliation import run_reconciliation


def reset_all(db: Session, *, keep_accounts: bool = True) -> dict:
    """Permanently delete all financial data, uploads, usage and audit history."""
    counts = {}
    for model in (ReconciliationMatch, ReviewItem, LineItem, Transaction, Document, ImportBatch, AIUsage,
                  AuditEvent):
        counts[model.__tablename__] = db.execute(delete(model)).rowcount
    if not keep_accounts:
        counts["accounts"] = db.execute(delete(Account)).rowcount
    upload_dir = get_settings().upload_dir
    removed = 0
    if upload_dir.exists():
        for f in upload_dir.iterdir():
            if f.is_file():
                f.unlink()
                removed += 1
    counts["uploaded_files"] = removed
    db.flush()
    seed_accounts(db)
    log_event(db, actor="user", event_type="data.reset", payload=counts)
    return counts


def load_demo(db: Session) -> dict:
    reset_all(db)
    data = bank_csv().encode()
    batch, txns, stats = import_bank_csv(db, data=data, text=data.decode(), filename="northwind-bank-demo.csv",
                                         source="demo")
    docs = []
    for name, blob in sample_documents():
        sniffed = files.sniff(blob, name)
        docs.append(process_document(db, data=blob, filename=name, sniffed=sniffed, business_name=BUSINESS))
    recon = run_reconciliation(db)
    log_event(db, actor="user", event_type="demo.loaded",
              payload={"transactions": len(txns), "documents": len(docs)})
    return {"transactions": len(txns), "documents": len(docs), "categorization": stats,
            "reconciliation": recon["summary"]}


def export_all(db: Session) -> dict:
    def rows(model) -> list[dict]:
        out = []
        for obj in db.scalars(select(model)):
            out.append({c.name: getattr(obj, c.name) for c in model.__table__.columns})
        return out

    return {m.__tablename__: rows(m) for m in (Account, ImportBatch, Document, LineItem, Transaction,
                                                ReviewItem, ReconciliationMatch, AIUsage, AuditEvent)}
