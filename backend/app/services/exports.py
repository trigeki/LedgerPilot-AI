"""CSV and Excel exports.

String cells beginning with = + - @ (or tab/CR) are prefixed with an apostrophe
to prevent CSV/formula injection when opened in a spreadsheet. Monetary values
are written as numbers (2 dp) computed from integer cents.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Sequence
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Account, AuditEvent, Transaction
from app.money import from_cents
from app.services.reconciliation import reconciliation_report
from app.services.reports import profit_and_loss

_DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(v):
    if isinstance(v, str) and v.startswith(_DANGEROUS):
        return "'" + v
    return v


Table = tuple[str, Sequence[str], list[list]]


def transactions_table(db: Session) -> Table:
    accounts = {a.id: a for a in db.scalars(select(Account))}
    rows = []
    for t in db.scalars(select(Transaction).order_by(Transaction.date, Transaction.id)):
        acc = accounts.get(t.account_id) if t.account_id else None
        sug = accounts.get(t.suggested_account_id) if t.suggested_account_id else None
        rows.append([t.id, t.date.isoformat(), t.description, t.vendor or "", from_cents(t.amount_cents),
                     acc.code if acc else "", acc.name if acc else "", sug.code if sug else "",
                     t.confidence if t.confidence is not None else "", t.status, ";".join(t.review_reasons or []),
                     t.categorized_by or "", t.source, t.duplicate_of_id or ""])
    return ("Transactions", ["id", "date", "description", "vendor", "amount", "account_code", "account_name",
                             "suggested_account_code", "confidence", "status", "review_reasons",
                             "categorized_by", "source", "duplicate_of"], rows)


def pnl_table(db: Session) -> Table:
    p = profit_and_loss(db)
    rows: list[list] = []
    for label, key, total in (("Revenue", "revenue", "total_revenue_cents"),
                              ("Cost of Goods Sold", "cogs", "total_cogs_cents"),
                              ("Operating Expenses", "expenses", "total_expenses_cents")):
        rows.append([label, "", ""])
        for r in p[key]:
            rows.append(["", f"{r['code']} {r['name']}", from_cents(r["total_cents"])])
        rows.append([f"Total {label}", "", from_cents(p[total])])
        if key == "cogs":
            rows.append(["Gross Profit", "", from_cents(p["gross_profit_cents"])])
    rows.append(["Net Income", "", from_cents(p["net_income_cents"])])
    rows.append([f"Excluded: {p['excluded_pending_review']['count']} transactions pending review", "", ""])
    return ("Profit and Loss", ["section", "account", "amount"], rows)


def reconciliation_table(db: Session) -> Table:
    r = reconciliation_report(db)
    rows: list[list] = []
    for status_key in ("matched", "unresolved"):
        for m in r[status_key]:
            t, d = m["transaction"], m["document"]
            rows.append([m["status"], t["id"], t["date"], t["description"], from_cents(t["amount_cents"]),
                         d["id"], d["filename"], d["vendor"] or "", from_cents(d["total_cents"]),
                         from_cents(m["amount_difference_cents"]), m["score"], "; ".join(m["reasons"])])
    for t in r["unmatched_transactions"]:
        rows.append(["unmatched_transaction", t["id"], t["date"], t["description"], from_cents(t["amount_cents"]),
                     "", "", "", "", "", "", ""])
    for d in r["unmatched_documents"]:
        rows.append(["unmatched_document", "", "", "", "", d["id"], d["filename"], d["vendor"] or "",
                     from_cents(d["total_cents"]), "", "", ""])
    return ("Reconciliation", ["status", "transaction_id", "date", "description", "bank_amount", "document_id",
                               "filename", "vendor", "document_total", "difference", "score", "reasons"], rows)


def audit_table(db: Session) -> Table:
    rows = [[e.id, e.ts.isoformat(), e.actor, e.event_type, e.entity_type or "", e.entity_id or "",
             str(e.payload)[:2000], e.hash] for e in db.scalars(select(AuditEvent).order_by(AuditEvent.id))]
    return ("Audit Log", ["id", "timestamp", "actor", "event_type", "entity_type", "entity_id", "payload",
                          "hash"], rows)


DATASETS = {"transactions": transactions_table, "pnl": pnl_table, "reconciliation": reconciliation_table,
            "audit": audit_table}


def _norm(v):
    return float(v) if isinstance(v, Decimal) else v


def to_csv(table: Table) -> bytes:
    _, headers, rows = table
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    for row in rows:
        w.writerow([safe_cell(v) if not isinstance(v, Decimal) else f"{v:.2f}" for v in row])
    return buf.getvalue().encode("utf-8-sig")


def to_xlsx(tables: Iterable[Table]) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for title, headers, rows in tables:
        ws = wb.create_sheet(title[:31])
        ws.append(list(headers))
        for c in ws[1]:
            c.font = Font(bold=True)
        for row in rows:
            ws.append([safe_cell(_norm(v)) for v in row])
        for idx, h in enumerate(headers, start=1):
            ws.column_dimensions[get_column_letter(idx)].width = min(48, max(10, len(h) + 4))
            if h in ("amount", "bank_amount", "document_total", "difference"):
                for (cell,) in ws.iter_rows(min_row=2, min_col=idx, max_col=idx):
                    cell.number_format = "#,##0.00"
        ws.freeze_panes = "A2"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
