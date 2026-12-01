"""Bank-statement CSV parsing with per-row error reporting.

Supported layouts (header names are matched case-insensitively):
* date, description, amount            (signed amount)
* date, description, debit, credit     (separate columns)
Optional: reference / id / check number, vendor / payee / merchant.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime

from app.money import MoneyParseError, to_cents

MAX_ROWS = 50_000
_ALIASES = {
    "date": ["date", "transaction date", "posted date", "posting date", "trans date", "value date"],
    "description": ["description", "memo", "details", "narrative", "transaction description", "name"],
    "amount": ["amount", "amount (usd)", "transaction amount", "value"],
    "debit": ["debit", "withdrawal", "withdrawals", "money out", "paid out"],
    "credit": ["credit", "deposit", "deposits", "money in", "paid in"],
    "reference": ["reference", "ref", "id", "transaction id", "check number", "check no", "fitid"],
    "vendor": ["vendor", "payee", "merchant", "counterparty"],
}
_DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%d/%m/%Y", "%Y/%m/%d", "%d-%b-%Y", "%b %d, %Y")


class CSVFormatError(ValueError):
    pass


@dataclass
class ParsedRow:
    row_number: int
    date: date
    description: str
    amount_cents: int
    reference: str | None = None
    vendor: str | None = None


@dataclass
class ParseResult:
    rows: list[ParsedRow] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    total_rows: int = 0


def parse_date(value: str) -> date:
    v = value.strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognised date '{v[:20]}'")


def _map_headers(headers: list[str]) -> dict[str, int]:
    norm = [h.strip().lower() for h in headers]
    mapping: dict[str, int] = {}
    for key, aliases in _ALIASES.items():
        for alias in aliases:
            if alias in norm:
                mapping[key] = norm.index(alias)
                break
    if "date" not in mapping or "description" not in mapping:
        raise CSVFormatError("CSV must have 'date' and 'description' columns")
    if "amount" not in mapping and not ("debit" in mapping or "credit" in mapping):
        raise CSVFormatError("CSV must have an 'amount' column or 'debit'/'credit' columns")
    return mapping


def parse_bank_csv(text: str) -> ParseResult:
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    try:
        headers = next(reader)
    except StopIteration as exc:
        raise CSVFormatError("CSV is empty") from exc
    m = _map_headers(headers)
    result = ParseResult()

    def cell(row: list[str], key: str) -> str:
        idx = m.get(key)
        return row[idx].strip() if idx is not None and idx < len(row) else ""

    for i, row in enumerate(reader, start=2):
        if not any(c.strip() for c in row):
            continue
        result.total_rows += 1
        if result.total_rows > MAX_ROWS:
            raise CSVFormatError(f"CSV exceeds {MAX_ROWS} rows")
        try:
            d = parse_date(cell(row, "date"))
            desc = cell(row, "description")
            if not desc:
                raise ValueError("description is empty")
            if "amount" in m:
                cents = to_cents(cell(row, "amount"))
                if cents is None:
                    raise ValueError("amount is empty")
            else:
                debit = to_cents(cell(row, "debit")) or 0
                credit = to_cents(cell(row, "credit")) or 0
                if debit and credit:
                    raise ValueError("row has both debit and credit")
                cents = credit - abs(debit)
            if cents == 0:
                raise ValueError("amount is zero")
            if abs(cents) > 10_000_000_00:
                raise ValueError("amount exceeds 10,000,000 sanity limit")
            result.rows.append(ParsedRow(i, d, desc[:500], cents, cell(row, "reference") or None,
                                         cell(row, "vendor") or None))
        except (ValueError, MoneyParseError) as exc:
            result.errors.append({"row": i, "error": str(exc)[:200]})
    return result
