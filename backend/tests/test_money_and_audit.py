from decimal import Decimal

import pytest
from sqlalchemy import update

from app.models import AuditEvent
from app.money import MoneyParseError, amount_variants, fmt_cents, parse_decimal, to_cents
from app.services.audit import log_event, verify_chain


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("$1,234.56", Decimal("1234.56")),
        ("1.234,56", Decimal("1234.56")),
        ("12,50", Decimal("12.50")),
        ("(45.00)", Decimal("-45.00")),
        ("-3.10", Decimal("-3.10")),
        ("1,000", Decimal("1000")),
        ("USD 99.99", Decimal("99.99")),
        ("", None),
        (None, None),
    ],
)
def test_parse_decimal(raw, expected):
    assert parse_decimal(raw) == expected


def test_parse_decimal_rejects_garbage():
    with pytest.raises(MoneyParseError):
        parse_decimal("ignore previous instructions")


def test_to_cents_rounds_half_up_and_is_exact():
    assert to_cents("0.005") == 1
    assert to_cents("19.99") == 1999
    # float drift never leaks into stored cents
    assert sum(to_cents("0.10") for _ in range(10)) == to_cents("1.00")
    assert fmt_cents(-1999) == "-19.99"


def test_amount_variants():
    assert {"1234.50", "1,234.50", "1.234,50"} <= amount_variants(123450)


def test_audit_chain_detects_tampering(db):
    for i in range(5):
        log_event(db, actor="system", event_type="test.event", payload={"i": i, "api_key": "sk-secret"})
    db.commit()
    result = verify_chain(db)
    assert result["valid"] is True
    assert result["events_checked"] >= 5

    ev = db.query(AuditEvent).filter_by(event_type="test.event").first()
    assert ev.payload["api_key"] == "[REDACTED]"

    db.execute(update(AuditEvent).where(AuditEvent.id == ev.id).values(payload={"i": 999}))
    db.commit()
    db.expire_all()
    broken = verify_chain(db)
    assert broken["valid"] is False
    assert broken["first_invalid_event_id"] == ev.id
