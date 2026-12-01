from __future__ import annotations

import re
from difflib import SequenceMatcher

_PREFIXES = re.compile(
    r"^(zelle payment (from|to)|zelle (from|to)|payment (from|to)|transfer (from|to)|mobile deposit|"
    r"pos|ach|debit|credit|card|purchase|recurring|online|pmt|dd|ppd|web|checkcard|"
    r"sq \*|sq\*|tst\*|tst \*|pp\*|paypal \*|ext|dbt|visa|mc)\s*[:*#-]?\s*",
    re.I,
)
_NOISE = re.compile(r"(#\s?\d+|\b\d{4,}\b|\b[A-Z]{2}\s*$|\*+|x{4}\d{4}|\bref\b.*$|\bid:.*$)", re.I)
_CORP = re.compile(r"\b(inc|llc|ltd|co|corp|corporation|company|gmbh|plc)\b\.?", re.I)


def normalize_vendor(text: str | None) -> str:
    """Reduce a raw bank description / vendor to a comparable key."""
    if not text:
        return ""
    t = text.strip()
    for _ in range(3):
        new = _PREFIXES.sub("", t)
        if new == t:
            break
        t = new
    t = _NOISE.sub(" ", t)
    t = _CORP.sub(" ", t)
    t = re.sub(r"[^a-z0-9& ]+", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip()


def display_vendor(description: str) -> str:
    key = normalize_vendor(description)
    words = key.split()[:4]
    return " ".join(w.upper() if len(w) <= 3 and w.isalpha() and w in {"aws", "ups", "usps", "dhl", "adp"}
                    else w.capitalize() for w in words) or description[:60]


def similarity(a: str | None, b: str | None) -> float:
    na, nb = normalize_vendor(a), normalize_vendor(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    ta, tb = set(na.split()), set(nb.split())
    jaccard = len(ta & tb) / len(ta | tb)
    contains = 0.9 if (na in nb or nb in na) else 0.0
    return max(SequenceMatcher(None, na, nb).ratio(), jaccard, contains)


def best_similarity(name: str | None, *candidates: str | None) -> float:
    return max((similarity(name, c) for c in candidates if c), default=0.0)
