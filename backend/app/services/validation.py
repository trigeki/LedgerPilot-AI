"""Deterministic checks of AI-extracted document data against the source.

The model's numbers are treated as *claims*. Each claim is verified:
* every extracted amount must literally appear in the document text;
* subtotal + tax must equal total (computed here with integer cents);
* line items must sum to the subtotal (or total when no subtotal);
* quantity x unit price must equal each line amount.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from app.ai.schemas import DocumentExtraction
from app.money import MoneyParseError, amount_variants, to_cents

ERROR, WARNING = "error", "warning"


@dataclass
class ValidatedDocument:
    vendor: str | None
    doc_date: date | None
    invoice_number: str | None
    currency: str
    subtotal_cents: int | None
    tax_cents: int | None
    total_cents: int | None
    line_items: list[dict] = field(default_factory=list)
    computed_line_total_cents: int | None = None
    issues: list[dict] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return any(i["severity"] == ERROR for i in self.issues)


def _issue(code: str, severity: str, message: str) -> dict:
    return {"code": code, "severity": severity, "message": message}


def _source_numbers(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def _in_source(cents: int, source: str) -> bool:
    for v in amount_variants(cents):
        if re.search(rf"(?<![\d.,]){re.escape(v)}(?![\d]|[.,]\d)", source):
            return True
    return False


def labelled_totals(source_text: str) -> set[int]:
    """Amounts printed next to a 'total' label, found by the deterministic parser (independent of the AI)."""
    from app.ai.heuristics import labelled_amounts

    found: set[int] = set()
    for raw in labelled_amounts(source_text, "total"):
        try:
            cents = to_cents(raw)
        except MoneyParseError:
            continue
        if cents is not None:
            found.add(cents)
    return found


def validate_extraction(ext: DocumentExtraction, source_text: str, *, today: date | None = None,
                        verify_against_source: bool = True) -> ValidatedDocument:
    today = today or date.today()
    issues: list[dict] = []
    cents: dict[str, int | None] = {}
    for name in ("subtotal", "tax", "total"):
        raw = getattr(ext, name)
        try:
            cents[name] = to_cents(raw)
        except MoneyParseError:
            cents[name] = None
            issues.append(_issue(f"{name}_unparseable", ERROR, f"{name} '{raw}' is not a valid amount"))

    total, subtotal, tax = cents["total"], cents["subtotal"], cents["tax"]
    if total is None:
        issues.append(_issue("total_missing", ERROR, "No total amount could be extracted"))
    elif total < 0:
        issues.append(_issue("total_negative", WARNING, "Total is negative (credit note?)"))

    if total is not None and subtotal is not None and tax is not None and subtotal + tax != total:
        issues.append(_issue("totals_inconsistent", ERROR,
                             f"subtotal {subtotal / 100:.2f} + tax {tax / 100:.2f} = "
                             f"{(subtotal + tax) / 100:.2f}, but total is {total / 100:.2f}"))

    items: list[dict] = []
    for idx, li in enumerate(ext.line_items, start=1):
        try:
            amount = to_cents(li.amount)
            unit = to_cents(li.unit_price) if li.unit_price else None
        except MoneyParseError:
            issues.append(_issue("line_item_unparseable", ERROR, f"line {idx}: amount is not a number"))
            continue
        qty_str = (li.quantity or "1").strip()
        try:
            qty = Decimal(qty_str)
        except InvalidOperation:
            qty, qty_str = Decimal(1), "1"
            issues.append(_issue("line_item_quantity", WARNING, f"line {idx}: quantity unreadable"))
        if unit is not None and amount is not None:
            expected = int((qty * unit).to_integral_value())
            if abs(expected - amount) > 1:
                issues.append(_issue("line_item_arithmetic", ERROR,
                                     f"line {idx}: {qty_str} x {unit / 100:.2f} != {amount / 100:.2f}"))
        items.append({"description": li.description[:500], "quantity": qty_str, "unit_price_cents": unit,
                      "amount_cents": amount or 0})

    computed = sum(i["amount_cents"] for i in items) if items else None
    target = subtotal if subtotal is not None else total
    if computed is not None and target is not None and computed != target:
        label = "subtotal" if subtotal is not None else "total"
        issues.append(_issue("line_items_mismatch", ERROR,
                             f"line items sum to {computed / 100:.2f} but {label} is {target / 100:.2f}"))

    if verify_against_source and total is not None:
        printed = labelled_totals(source_text)
        if printed and total not in printed:
            shown = ", ".join(f"{c / 100:.2f}" for c in sorted(printed))
            issues.append(_issue("total_disagrees_with_document", ERROR,
                                 f"AI total {total / 100:.2f} differs from the printed total ({shown})"))

    if verify_against_source:
        src = _source_numbers(source_text)
        for name in ("total", "subtotal", "tax"):
            value = cents[name]
            if value is not None and not _in_source(value, src):
                issues.append(_issue(f"{name}_not_in_source", ERROR,
                                     f"extracted {name} {value / 100:.2f} does not appear in the document"))
    else:
        issues.append(_issue("unverifiable_source", ERROR,
                             "Document has no text layer; amounts could not be verified against the source"))

    doc_date = None
    if ext.document_date:
        doc_date = date.fromisoformat(ext.document_date)
        if doc_date > today + timedelta(days=1) or doc_date.year < 2000:
            issues.append(_issue("date_implausible", WARNING, f"document date {doc_date} looks implausible"))
    else:
        issues.append(_issue("date_missing", WARNING, "No document date found"))

    if not (ext.vendor or "").strip():
        issues.append(_issue("vendor_missing", WARNING, "No vendor/counterparty found"))

    return ValidatedDocument(
        vendor=(ext.vendor or "").strip() or None,
        doc_date=doc_date,
        invoice_number=(ext.invoice_number or "").strip() or None,
        currency=(ext.currency or "USD").upper()[:3],
        subtotal_cents=subtotal,
        tax_cents=tax,
        total_cents=total,
        line_items=items,
        computed_line_total_cents=computed,
        issues=issues,
    )
