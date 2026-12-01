"""Deterministic money helpers.

All authoritative amounts are stored as integer cents. Conversions use
`Decimal` with banker-independent ROUND_HALF_UP, which matches how most
invoices and receipts round.
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

_CLEAN_RE = re.compile(r"[^\d.,\-()]")


class MoneyParseError(ValueError):
    pass


def parse_decimal(value: str | int | float | Decimal | None) -> Decimal | None:
    """Parse a human/AI supplied amount like "$1,234.50", "(12.00)", "1.234,50"."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(repr(value))
    raw = str(value).strip()
    if not raw:
        return None
    negative = raw.startswith("-") or (raw.startswith("(") and raw.endswith(")")) or raw.endswith("-")
    cleaned = _CLEAN_RE.sub("", raw).replace("(", "").replace(")", "").replace("-", "")
    if not cleaned or not any(ch.isdigit() for ch in cleaned):
        raise MoneyParseError(f"not a monetary amount: {value!r}")
    # Disambiguate thousands/decimal separators.
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):  # European 1.234,56
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:  # 1,234.56
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        head, _, tail = cleaned.rpartition(",")
        if len(tail) == 2 and cleaned.count(",") == 1:  # 12,50 -> decimal comma
            cleaned = f"{head}.{tail}"
        else:  # 1,234 -> thousands
            cleaned = cleaned.replace(",", "")
    if cleaned.count(".") > 1:
        raise MoneyParseError(f"ambiguous amount: {value!r}")
    try:
        dec = Decimal(cleaned)
    except InvalidOperation as exc:  # pragma: no cover - guarded above
        raise MoneyParseError(f"invalid amount: {value!r}") from exc
    return -dec if negative else dec


def to_cents(value: str | int | float | Decimal | None) -> int | None:
    dec = parse_decimal(value)
    if dec is None:
        return None
    return int((dec * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def from_cents(cents: int | None) -> Decimal | None:
    if cents is None:
        return None
    return (Decimal(cents) / 100).quantize(Decimal("0.01"))


def fmt_cents(cents: int | None) -> str:
    if cents is None:
        return ""
    return f"{from_cents(cents):.2f}"


def amount_variants(cents: int) -> set[str]:
    """String renderings of an amount that may appear in a source document."""
    d = from_cents(abs(cents))
    assert d is not None
    plain = f"{d:.2f}"
    grouped = f"{d:,.2f}"
    euro = grouped.replace(",", "_").replace(".", ",").replace("_", ".")
    variants = {plain, grouped, euro, plain.replace(".", ",")}
    if d == d.to_integral_value():
        variants |= {f"{int(d)}", f"{int(d):,}"}
    return variants
