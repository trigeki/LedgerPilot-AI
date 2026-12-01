from __future__ import annotations

import json
from datetime import date as Date
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ai.service import AIService, ProviderConfigError
from app.api.serializers import account_out, doc_out, reasons_out, txn_out
from app.config import get_settings
from app.db import get_db
from app.models import (
    Account,
    AIUsage,
    AuditEvent,
    Document,
    ReconciliationMatch,
    ReviewItem,
    Transaction,
)
from app.money import MoneyParseError, to_cents
from app.services import data_admin, exports, files
from app.services.audit import log_event, verify_chain
from app.services.bank_csv import CSVFormatError
from app.services.categorization import categorize_transactions
from app.services.documents import process_document
from app.services.duplicates import flag_transaction_duplicates
from app.services.imports import import_bank_csv
from app.services.reconciliation import reconciliation_report, run_reconciliation
from app.services.reports import dashboard, profit_and_loss
from app.services.review import close_reviews, open_review

router = APIRouter()


def _accounts(db: Session) -> dict[int, Account]:
    return {a.id: a for a in db.scalars(select(Account))}


def _ai() -> AIService:
    try:
        return AIService()
    except ProviderConfigError as exc:
        raise HTTPException(503, str(exc)) from exc


# ------------------------------------------------------------------ system
@router.get("/ai/status")
def ai_status():
    s = get_settings()
    configured = True
    error = None
    try:
        AIService(s)
    except ProviderConfigError as exc:
        configured, error = False, str(exc)
    return {"provider": s.ai_provider, "model": s.active_model, "configured": configured, "error": error,
            "review_confidence_threshold": s.review_confidence_threshold,
            "cost_tracking_enabled": s.ai_provider == "mock" or (
                s.ai_input_cost_per_mtok is not None and s.ai_output_cost_per_mtok is not None),
            "max_upload_mb": s.max_upload_mb}


@router.get("/ai/usage")
def ai_usage(db: Session = Depends(get_db)):
    rows = db.execute(select(AIUsage.provider, AIUsage.model, AIUsage.operation, func.count(),
                             func.sum(AIUsage.items), func.sum(AIUsage.input_tokens),
                             func.sum(AIUsage.output_tokens), func.avg(AIUsage.latency_ms),
                             func.max(AIUsage.latency_ms), func.sum(AIUsage.cost_usd),
                             ).group_by(AIUsage.provider, AIUsage.model, AIUsage.operation)).all()
    failures = dict(db.execute(select(AIUsage.operation, func.count()).where(AIUsage.success.is_(False))
                               .group_by(AIUsage.operation)).all())
    estimated = db.scalar(select(func.count()).where(AIUsage.tokens_estimated.is_(True))) or 0
    return {
        "tokens_estimated": estimated > 0,
        "by_operation": [
            {"provider": r[0], "model": r[1], "operation": r[2], "calls": r[3], "items": int(r[4] or 0),
             "input_tokens": int(r[5] or 0), "output_tokens": int(r[6] or 0),
             "avg_latency_ms": round(float(r[7] or 0), 2), "max_latency_ms": round(float(r[8] or 0), 2),
             "cost_usd": None if r[9] is None else round(float(r[9]), 6), "failures": failures.get(r[2], 0)}
            for r in rows
        ],
    }


@router.get("/dashboard")
def get_dashboard(db: Session = Depends(get_db)):
    return dashboard(db)


# ---------------------------------------------------------------- accounts
class AccountIn(BaseModel):
    code: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9.\-]+$")
    name: str = Field(min_length=1, max_length=120)
    type: Literal["revenue", "cogs", "expense", "asset", "liability", "equity"]
    description: str = Field(default="", max_length=500)
    keywords: list[str] = Field(default_factory=list, max_length=100)
    active: bool = True


@router.get("/accounts")
def list_accounts(db: Session = Depends(get_db)):
    return [account_out(a) for a in db.scalars(select(Account).order_by(Account.code))]


@router.post("/accounts", status_code=201)
def create_account(body: AccountIn, db: Session = Depends(get_db)):
    if db.scalar(select(Account).where(Account.code == body.code)):
        raise HTTPException(409, f"account code {body.code} already exists")
    acc = Account(**body.model_dump())
    db.add(acc)
    db.flush()
    log_event(db, actor="user", event_type="account.created", entity_type="account", entity_id=acc.id,
              payload=body.model_dump())
    db.commit()
    return account_out(acc)


@router.put("/accounts/{account_id}")
def update_account(account_id: int, body: AccountIn, db: Session = Depends(get_db)):
    acc = db.get(Account, account_id)
    if not acc:
        raise HTTPException(404, "account not found")
    clash = db.scalar(select(Account).where(Account.code == body.code, Account.id != account_id))
    if clash:
        raise HTTPException(409, f"account code {body.code} already exists")
    before = account_out(acc)
    for k, v in body.model_dump().items():
        setattr(acc, k, v)
    log_event(db, actor="user", event_type="account.updated", entity_type="account", entity_id=acc.id,
              payload={"before": before, "after": body.model_dump()})
    db.commit()
    return account_out(acc)


@router.delete("/accounts/{account_id}")
def deactivate_account(account_id: int, db: Session = Depends(get_db)):
    """Accounts are deactivated, not deleted, so historical postings stay intact."""
    acc = db.get(Account, account_id)
    if not acc:
        raise HTTPException(404, "account not found")
    acc.active = False
    log_event(db, actor="user", event_type="account.deactivated", entity_type="account", entity_id=acc.id)
    db.commit()
    return account_out(acc)


# ------------------------------------------------------------------ upload
@router.post("/uploads", status_code=201)
async def upload(file: UploadFile = File(...), db: Session = Depends(get_db)):
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"file exceeds {get_settings().max_upload_mb} MB limit")
    name = file.filename or "upload"
    try:
        sniffed = files.sniff(data, name)
    except files.UploadRejected as exc:
        log_event(db, actor="system", event_type="upload.rejected",
                  payload={"filename": files.safe_filename(name), "reason": str(exc)})
        db.commit()
        raise HTTPException(422, str(exc)) from exc
    ai = _ai()
    if sniffed.kind == "csv":
        try:
            batch, txns, stats = import_bank_csv(db, data=data, text=sniffed.text or "", filename=name, ai=ai)
        except CSVFormatError as exc:
            db.rollback()
            raise HTTPException(422, str(exc)) from exc
        db.commit()
        return {"type": "bank_csv", "import_batch": {
            "id": batch.id, "filename": batch.filename, "rows_total": batch.rows_total,
            "rows_imported": batch.rows_imported, "rows_failed": batch.rows_failed, "errors": batch.errors[:50]},
            "stats": stats}
    doc = process_document(db, data=data, filename=name, sniffed=sniffed, ai=ai)
    db.commit()
    return {"type": "document", "document": doc_out(doc, _accounts(db))}


# -------------------------------------------------------------- documents
@router.get("/documents")
def list_documents(db: Session = Depends(get_db)):
    acc = _accounts(db)
    return [doc_out(d, acc) for d in db.scalars(select(Document).order_by(Document.id.desc()))]


@router.get("/documents/{doc_id}")
def get_document(doc_id: int, db: Session = Depends(get_db)):
    d = db.get(Document, doc_id)
    if not d:
        raise HTTPException(404, "document not found")
    return doc_out(d, _accounts(db), include_text=True)


@router.post("/documents/{doc_id}/post", status_code=201)
def post_document(doc_id: int, db: Session = Depends(get_db)):
    """Create a ledger transaction from a document that has no bank counterpart (e.g. cash receipt)."""
    d = db.get(Document, doc_id)
    if not d:
        raise HTTPException(404, "document not found")
    if d.status not in ("processed", "approved"):
        raise HTTPException(409, "document must be reviewed/approved before posting")
    if d.posted_transaction_id or d.duplicate_of_id:
        raise HTTPException(409, "document is already posted or is a duplicate")
    if db.scalar(select(ReconciliationMatch).where(ReconciliationMatch.document_id == d.id,
                                                   ReconciliationMatch.status.in_(("matched", "confirmed")))):
        raise HTTPException(409, "document is matched to a bank transaction; posting would double count")
    if d.total_cents is None or d.suggested_account_id is None or d.doc_date is None:
        raise HTTPException(409, "document needs a total, date and account before posting")
    base = get_settings().base_currency
    if (d.currency or base) != base:
        raise HTTPException(409, f"document currency {d.currency} differs from base currency {base}; "
                                 "multi-currency posting is not supported")
    amount = d.total_cents if d.direction == "income" else -d.total_cents
    t = Transaction(source="document", document_id=d.id, date=d.doc_date,
                    description=f"{d.vendor or d.filename} {d.invoice_number or ''}".strip(), vendor=d.vendor,
                    reference=d.invoice_number, amount_cents=amount, account_id=d.suggested_account_id,
                    suggested_account_id=d.suggested_account_id, confidence=d.confidence,
                    explanation=d.explanation, categorized_by="user", status="approved")
    db.add(t)
    db.flush()
    d.posted_transaction_id = t.id
    log_event(db, actor="user", event_type="document.posted", entity_type="document", entity_id=d.id,
              payload={"transaction_id": t.id, "amount_cents": amount})
    db.commit()
    return txn_out(t, _accounts(db))


# ----------------------------------------------------------- transactions
@router.get("/transactions")
def list_transactions(status: str | None = None, q: str | None = Query(default=None, max_length=100),
                      account_id: int | None = None, limit: int = Query(default=100, ge=1, le=1000),
                      offset: int = Query(default=0, ge=0), db: Session = Depends(get_db)):
    stmt = select(Transaction)
    if status:
        stmt = stmt.where(Transaction.status == status)
    if account_id:
        stmt = stmt.where(Transaction.account_id == account_id)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Transaction.description.ilike(like), Transaction.vendor.ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Transaction.date.desc(), Transaction.id.desc()).limit(limit).offset(offset))
    acc = _accounts(db)
    return {"total": total, "items": [txn_out(t, acc) for t in rows]}


class ManualTxnIn(BaseModel):
    date: Date
    description: str = Field(min_length=1, max_length=500)
    amount: str = Field(max_length=32, description="Signed: positive = money in")
    account_id: int


@router.post("/transactions", status_code=201)
def create_transaction(body: ManualTxnIn, db: Session = Depends(get_db)):
    try:
        cents = to_cents(body.amount)
    except MoneyParseError as exc:
        raise HTTPException(422, "amount is not a valid number") from exc
    if not cents:
        raise HTTPException(422, "amount must be non-zero")
    if not db.get(Account, body.account_id):
        raise HTTPException(422, "unknown account")
    t = Transaction(source="manual", date=body.date, description=body.description, vendor=None,
                    amount_cents=cents, account_id=body.account_id, suggested_account_id=body.account_id,
                    categorized_by="user", status="approved", explanation="Entered manually.")
    db.add(t)
    db.flush()
    log_event(db, actor="user", event_type="transaction.created", entity_type="transaction", entity_id=t.id,
              payload={"amount_cents": cents, "account_id": body.account_id})
    db.commit()
    return txn_out(t, _accounts(db))


class TxnPatch(BaseModel):
    account_id: int
    note: str | None = Field(default=None, max_length=500)


@router.patch("/transactions/{txn_id}")
def recategorize(txn_id: int, body: TxnPatch, db: Session = Depends(get_db)):
    return _resolve_transaction(db, txn_id, "correct", body.account_id, body.note)


@router.post("/transactions/recategorize")
def recategorize_pending(db: Session = Depends(get_db)):
    """Re-run categorisation for items still awaiting review (e.g. after switching provider)."""
    txns = list(db.scalars(select(Transaction).where(Transaction.status == "needs_review",
                                                     Transaction.duplicate_of_id.is_(None))))
    stats = categorize_transactions(db, txns, ai=_ai())
    db.commit()
    return {"processed": len(txns), "stats": stats}


@router.post("/duplicates/scan")
def scan_duplicates(db: Session = Depends(get_db)):
    txns = list(db.scalars(select(Transaction).where(Transaction.duplicate_of_id.is_(None),
                                                     Transaction.status != "rejected")))
    n = flag_transaction_duplicates(db, txns)
    db.commit()
    return {"flagged": n}


# ------------------------------------------------------------------ review
@router.get("/review")
def review_queue(db: Session = Depends(get_db)):
    acc = _accounts(db)
    items = []
    for r in db.scalars(select(ReviewItem).where(ReviewItem.status == "open").order_by(ReviewItem.id)):
        entity = db.get(Transaction if r.entity_type == "transaction" else Document, r.entity_id)
        if entity is None:
            continue
        items.append({"id": r.id, "entity_type": r.entity_type, "entity_id": r.entity_id,
                      "reasons": reasons_out(r.reasons), "created_at": r.created_at.isoformat(),
                      "entity": txn_out(entity, acc) if r.entity_type == "transaction" else doc_out(entity, acc)})
    return {"total": len(items), "items": items}


class ResolveIn(BaseModel):
    action: Literal["approve", "correct", "reject"]
    account_id: int | None = None
    note: str | None = Field(default=None, max_length=500)
    # Document-only corrections
    vendor: str | None = Field(default=None, max_length=255)
    total: str | None = Field(default=None, max_length=32)
    date: Date | None = None


@router.post("/review/{item_id}/resolve")
def resolve_review(item_id: int, body: ResolveIn, db: Session = Depends(get_db)):
    item = db.get(ReviewItem, item_id)
    if not item or item.status != "open":
        raise HTTPException(404, "open review item not found")
    if item.entity_type == "transaction":
        return _resolve_transaction(db, item.entity_id, body.action, body.account_id, body.note)
    return _resolve_document(db, item.entity_id, body)


def _resolve_transaction(db: Session, txn_id: int, action: str, account_id: int | None, note: str | None):
    t = db.get(Transaction, txn_id)
    if not t:
        raise HTTPException(404, "transaction not found")
    before = {"account_id": t.account_id, "suggested_account_id": t.suggested_account_id, "status": t.status}
    if action == "reject":
        t.status, t.account_id = "rejected", None
    else:
        target = account_id if action == "correct" else (account_id or t.suggested_account_id)
        acc = db.get(Account, target) if target else None
        if not acc or not acc.active:
            raise HTTPException(422, "a valid, active account is required")
        t.account_id = acc.id
        t.status = "approved"
        t.categorized_by = "user"
        if "possible_duplicate" in (t.review_reasons or []):
            t.duplicate_of_id = None  # reviewer confirmed it is not a duplicate
    t.review_reasons = []
    resolution = {"approve": "approved", "correct": "corrected", "reject": "rejected"}[action]
    if action == "approve" and account_id and account_id != t.suggested_account_id:
        resolution = "corrected"
    close_reviews(db, "transaction", t.id, resolution, note)
    log_event(db, actor="user", event_type=f"review.transaction_{resolution}", entity_type="transaction",
              entity_id=t.id, payload={"before": before, "after": {"account_id": t.account_id, "status": t.status},
                                       "ai_suggested_account_id": t.suggested_account_id, "note": note})
    db.commit()
    return txn_out(t, _accounts(db))


def _resolve_document(db: Session, doc_id: int, body: ResolveIn):
    d = db.get(Document, doc_id)
    if not d:
        raise HTTPException(404, "document not found")
    before = {"status": d.status, "vendor": d.vendor, "total_cents": d.total_cents,
              "date": d.doc_date.isoformat() if d.doc_date else None, "account_id": d.suggested_account_id}
    if body.action == "reject":
        d.status = "rejected"
    else:
        if body.account_id is not None:
            acc = db.get(Account, body.account_id)
            if not acc:
                raise HTTPException(422, "unknown account")
            d.suggested_account_id = acc.id
        if body.vendor is not None:
            d.vendor = body.vendor.strip() or None
        if body.total is not None:
            try:
                d.total_cents = to_cents(body.total)
            except MoneyParseError as exc:
                raise HTTPException(422, "total is not a valid number") from exc
        if body.date is not None:
            d.doc_date = body.date
        if d.suggested_account_id is None:
            raise HTTPException(422, "an account is required to approve a document")
        d.status = "approved"
    resolution = "rejected" if body.action == "reject" else ("corrected" if body.action == "correct" else "approved")
    close_reviews(db, "document", d.id, resolution, body.note)
    log_event(db, actor="user", event_type=f"review.document_{resolution}", entity_type="document", entity_id=d.id,
              payload={"before": before, "after": {"status": d.status, "vendor": d.vendor,
                                                   "total_cents": d.total_cents,
                                                   "account_id": d.suggested_account_id},
                       "note": body.note})
    db.commit()
    return doc_out(d, _accounts(db))


# ---------------------------------------------------------- reconciliation
@router.post("/reconciliation/run")
def reconcile(db: Session = Depends(get_db)):
    report = run_reconciliation(db)
    db.commit()
    return report


@router.get("/reconciliation/report")
def get_reconciliation(db: Session = Depends(get_db)):
    return reconciliation_report(db)


@router.post("/reconciliation/matches/{match_id}/{decision}")
def decide_match(match_id: int, decision: Literal["confirm", "reject"], db: Session = Depends(get_db)):
    m = db.get(ReconciliationMatch, match_id)
    if not m:
        raise HTTPException(404, "match not found")
    m.status = "confirmed" if decision == "confirm" else "rejected"
    log_event(db, actor="user", event_type=f"reconciliation.match_{m.status}", entity_type="match",
              entity_id=m.id, payload={"transaction_id": m.transaction_id, "document_id": m.document_id})
    if decision == "confirm" and m.amount_difference_cents:
        open_review(db, "transaction", m.transaction_id, ["reconciliation_mismatch"])
    db.commit()
    return {"id": m.id, "status": m.status}


# ----------------------------------------------------------------- reports
@router.get("/reports/pnl")
def pnl(start: Date | None = None, end: Date | None = None, db: Session = Depends(get_db)):
    if start and end and start > end:
        raise HTTPException(422, "start must be before end")
    return profit_and_loss(db, start, end)


@router.get("/exports/{dataset}.{fmt}")
def export(dataset: Literal["transactions", "pnl", "reconciliation", "audit", "all"],
           fmt: Literal["csv", "xlsx"], db: Session = Depends(get_db)):
    if dataset == "all":
        if fmt != "xlsx":
            raise HTTPException(422, "the 'all' export is only available as xlsx")
        tables = [fn(db) for fn in exports.DATASETS.values()]
    else:
        tables = [exports.DATASETS[dataset](db)]
    log_event(db, actor="user", event_type="export.downloaded", payload={"dataset": dataset, "format": fmt})
    db.commit()
    if fmt == "csv":
        body, media = exports.to_csv(tables[0]), "text/csv; charset=utf-8"
    else:
        body = exports.to_xlsx(tables)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(body, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="ledgerpilot-{dataset}.{fmt}"'})


# ------------------------------------------------------------------- audit
@router.get("/audit")
def audit_log(limit: int = Query(default=200, ge=1, le=2000), event_type: str | None = None,
              db: Session = Depends(get_db)):
    stmt = select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)
    if event_type:
        stmt = stmt.where(AuditEvent.event_type.like(f"{event_type}%"))
    return [{"id": e.id, "ts": e.ts.isoformat(), "actor": e.actor, "event_type": e.event_type,
             "entity_type": e.entity_type, "entity_id": e.entity_id, "payload": e.payload, "hash": e.hash}
            for e in db.scalars(stmt)]


@router.get("/audit/verify")
def audit_verify(db: Session = Depends(get_db)):
    return verify_chain(db)


# ------------------------------------------------------------- data rights
@router.post("/demo/load")
def demo_load(db: Session = Depends(get_db)):
    _ai()
    result = data_admin.load_demo(db)
    db.commit()
    return result


class ResetIn(BaseModel):
    confirm: Literal["DELETE ALL DATA"]


@router.post("/data/reset")
def data_reset(body: ResetIn, db: Session = Depends(get_db)):
    counts = data_admin.reset_all(db)
    db.commit()
    return {"deleted": counts}


@router.get("/data/export")
def data_export(db: Session = Depends(get_db)):
    payload = data_admin.export_all(db)
    log_event(db, actor="user", event_type="data.exported")
    db.commit()
    return Response(json.dumps(payload, default=str, indent=1), media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="ledgerpilot-export.json"'})

