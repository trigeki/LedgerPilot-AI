"""Deterministic, rule-based interpretation used by the mock provider.

This is intentionally simple (regexes + keyword lists). It lets the full
pipeline, the test-suite and the evaluation harness run offline, and acts as a
baseline that real LLM providers should beat. It is *not* a substitute for a
real model on messy documents.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime

_AMOUNT = r"[-(]?\$?\s?\d{1,3}(?:[,.]\d{3})*(?:[.,]\d{2})?\)?|[-(]?\$?\s?\d+(?:[.,]\d{2})?\)?"
_DATE_PATTERNS = [
    (re.compile(r"\b(\d{4}-\d{2}-\d{2})\b"), "%Y-%m-%d"),
    (re.compile(r"\b(\d{1,2}/\d{1,2}/\d{4})\b"), "%m/%d/%Y"),
    (re.compile(r"\b([A-Z][a-z]{2,8} \d{1,2}, \d{4})\b"), "%B %d, %Y"),
    (re.compile(r"\b([A-Z][a-z]{2} \d{1,2}, \d{4})\b"), "%b %d, %Y"),
    (re.compile(r"\b(\d{1,2} [A-Z][a-z]{2,8} \d{4})\b"), "%d %B %Y"),
]
_FIELD = {
    "vendor": re.compile(r"^\s*(?:vendor|from|seller|merchant|billed by|issued by)\s*[:\-]\s*(.+)$", re.I | re.M),
    "bill_to": re.compile(r"^\s*(?:bill to|billed to|customer)\s*[:\-]\s*(.+)$", re.I | re.M),
    "invoice_number": re.compile(
        r"(?:invoice|inv|receipt|order)\s*(?:number|no\.?|#|num)\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-/]{1,40})", re.I
    ),
    "subtotal": re.compile(rf"^\s*sub[\s-]?total\s*[:\-]?\s*(?:[A-Z]{{3}}\s*)?({_AMOUNT})\s*$", re.I | re.M),
    "tax": re.compile(
        rf"^\s*(?:sales\s+)?(?:tax|vat|gst|hst)(?:\s*\([^)]*\))?\s*[:\-]?\s*(?:[A-Z]{{3}}\s*)?({_AMOUNT})\s*$",
        re.I | re.M,
    ),
    "total": re.compile(
        rf"^\s*(?:grand\s+total|total\s+due|amount\s+due|balance\s+due|total)\s*[:\-]?\s*(?:[A-Z]{{3}}\s*)?({_AMOUNT})\s*$",
        re.I | re.M,
    ),
    "currency": re.compile(r"\b(USD|EUR|GBP|CAD|AUD)\b"),
}
# "Description   2 x 15.00   30.00"  or  "Description  30.00"
_LINE_ITEM = re.compile(
    rf"^\s*(?P<desc>[A-Za-z][^\n]{{2,80}}?)\s{{2,}}(?:(?P<qty>\d+(?:\.\d+)?)\s*[x@×]\s*(?P<unit>{_AMOUNT})\s{{2,}})?(?P<amount>{_AMOUNT})\s*$",
    re.M,
)
_NON_ITEM_WORDS = re.compile(r"\b(sub[\s-]?total|total|tax|vat|gst|hst|amount due|balance|paid|change|cash|"
                             r"invoice|date|due|terms|card|visa|mastercard)\b", re.I)


def _clean_amount(raw: str) -> str:
    return raw.replace("$", "").replace(" ", "").strip()


def labelled_amounts(text: str, field: str) -> list[str]:
    """All amounts printed next to a label for `field` ("subtotal", "tax" or "total")."""
    return [_clean_amount(a) for a in _FIELD[field].findall(text)]


def parse_date(text: str) -> str | None:
    for rx, fmt in _DATE_PATTERNS:
        for m in rx.finditer(text):
            try:
                return datetime.strptime(m.group(1), fmt).date().isoformat()
            except ValueError:
                continue
    return None


def extract_fields(text: str, own_business_names: Sequence[str] = ()) -> dict:
    """Best-effort field extraction from document text."""
    out: dict = {"line_items": []}
    m = _FIELD["vendor"].search(text)
    vendor = m.group(1).strip() if m else None
    if not vendor:
        for line in text.splitlines():
            line = line.strip()
            if line and not re.search(r"(invoice|receipt|tax|date|page|bill to)", line, re.I) and len(line) < 80:
                vendor = line
                break
    out["vendor"] = vendor
    bill_to = _FIELD["bill_to"].search(text)
    names = [n.lower() for n in own_business_names if n]
    is_income = bool(vendor and any(n in vendor.lower() for n in names))
    if is_income and bill_to:
        out["counterparty"] = bill_to.group(1).strip()
    out["direction"] = "income" if is_income else "expense"
    inv = _FIELD["invoice_number"].search(text)
    out["invoice_number"] = inv.group(1).strip() if inv else None
    out["document_date"] = parse_date(text)
    for key in ("subtotal", "tax", "total"):
        found = _FIELD[key].findall(text)
        out[key] = _clean_amount(found[-1]) if found else None
    cur = _FIELD["currency"].search(text)
    out["currency"] = cur.group(1) if cur else ("USD" if "$" in text else None)
    for lm in _LINE_ITEM.finditer(text):
        desc = lm.group("desc").strip()
        if _NON_ITEM_WORDS.search(desc):
            continue
        out["line_items"].append(
            {
                "description": desc,
                "quantity": lm.group("qty"),
                "unit_price": _clean_amount(lm.group("unit")) if lm.group("unit") else None,
                "amount": _clean_amount(lm.group("amount")),
            }
        )
    lowered = text.lower()
    out["document_type"] = "invoice" if "invoice" in lowered else ("receipt" if "receipt" in lowered else "other")
    return out


def keyword_categorize(text: str, amount_cents: int, accounts: Sequence[dict]) -> tuple[str, float, str]:
    """Return (account_code, confidence, explanation) using keyword matching."""
    norm = f" {re.sub(r'[^a-z0-9&.]+', ' ', text.lower())} "
    hits: list[tuple[int, str, str, str]] = []  # (keyword length, code, name, keyword)
    for acc in accounts:
        if amount_cents > 0 and acc["type"] not in ("revenue",):
            continue
        if amount_cents < 0 and acc["type"] == "revenue":
            continue
        for kw in acc.get("keywords") or []:
            kw_norm = re.sub(r"[^a-z0-9&.]+", " ", kw.lower()).strip()
            if kw_norm and f" {kw_norm} " in norm:
                hits.append((len(kw_norm), acc["code"], acc["name"], kw))
    if hits:
        hits.sort(reverse=True)
        best_len, code, name, kw = hits[0]
        distinct = {h[1] for h in hits}
        if len(distinct) > 1:
            others = ", ".join(sorted({h[2] for h in hits if h[1] != code}))
            return code, 0.62, (f"Matched keyword '{kw}' for {name}, but the description also matches "
                                f"{others}; ambiguous.")
        conf = 0.93 if best_len >= 5 else 0.84
        return code, conf, f"Description contains '{kw}', a keyword associated with {name}."
    if amount_cents > 0:
        return "4000", 0.55, "Incoming payment with no specific keywords; defaulted to Sales Revenue."
    return "9999", 0.2, "No keyword from the chart of accounts matched this description."
