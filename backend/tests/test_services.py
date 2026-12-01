import random
from datetime import date

import pytest

from app.ai.schemas import DocumentExtraction
from app.models import Account, Document, Transaction
from app.services.bank_csv import CSVFormatError, parse_bank_csv
from app.services.categorization import decide
from app.services.duplicates import duplicate_score
from app.services.exports import safe_cell, to_csv
from app.services.files import UploadRejected, safe_filename, sniff
from app.services.reconciliation import score_pair
from app.services.reports import profit_and_loss
from app.services.validation import validate_extraction


# ------------------------------------------------------------------ CSV
def test_csv_signed_amounts_and_row_errors():
    text = "Date,Description,Amount\n2026-01-02,Coffee,-4.50\nnot-a-date,Bad,1\n2026-01-03,,5\n01/04/2026,Payout,100\n"
    r = parse_bank_csv(text)
    assert [row.amount_cents for row in r.rows] == [-450, 10000]
    assert [e["row"] for e in r.errors] == [3, 4]
    assert r.total_rows == 4


def test_csv_debit_credit_columns():
    r = parse_bank_csv("Posted Date,Memo,Debit,Credit\n2026-02-01,Rent,1200.00,\n2026-02-02,Client,,500\n")
    assert [row.amount_cents for row in r.rows] == [-120000, 50000]


def test_csv_missing_columns():
    with pytest.raises(CSVFormatError):
        parse_bank_csv("foo,bar\n1,2\n")


# ------------------------------------------------------------ file sniffing
def test_sniff_rejects_binary_and_empty():
    with pytest.raises(UploadRejected):
        sniff(b"MZ\x90\x00\x03\x00\x00\x00", "evil.pdf")
    with pytest.raises(UploadRejected):
        sniff(b"", "x.txt")
    with pytest.raises(UploadRejected):
        sniff(b"%PDF-1.4 garbage that is not a pdf", "broken.pdf")


def test_safe_filename():
    assert safe_filename("../../etc/passwd") == "passwd"
    assert safe_filename("in<v>oice?.pdf") == "in_v_oice_.pdf"


# ------------------------------------------------------------- validation
def _ext(**kw):
    base = {"document_type": "invoice", "direction": "expense", "vendor": "Acme", "document_date": "2026-01-05",
            "invoice_number": "A-1", "currency": "USD", "subtotal": "100.00", "tax": "8.00", "total": "108.00",
            "line_items": [{"description": "Widget", "quantity": "2", "unit_price": "50.00", "amount": "100.00"}],
            "suggested_account_code": "6300", "confidence": 0.9, "explanation": "x"}
    base.update(kw)
    return DocumentExtraction.model_validate(base)


SOURCE = "Acme\nInvoice A-1\nWidget 2 x 50.00 100.00\nSubtotal 100.00\nTax 8.00\nTotal 108.00"


def test_validation_passes_consistent_document():
    v = validate_extraction(_ext(), SOURCE, today=date(2026, 2, 1))
    assert not v.has_errors, v.issues
    assert v.total_cents == 10800 and v.computed_line_total_cents == 10000


def test_validation_catches_hallucinated_total():
    v = validate_extraction(_ext(total="1080.00", subtotal=None, tax=None,
                                 line_items=[]), SOURCE, today=date(2026, 2, 1))
    assert "total_not_in_source" in {i["code"] for i in v.issues}


def test_validation_catches_inconsistent_totals_and_line_items():
    v = validate_extraction(_ext(tax="9.00"), SOURCE + " 9.00", today=date(2026, 2, 1))
    assert "totals_inconsistent" in {i["code"] for i in v.issues}
    v2 = validate_extraction(_ext(line_items=[{"description": "W", "quantity": "3", "unit_price": "50.00",
                                               "amount": "100.00"}]), SOURCE, today=date(2026, 2, 1))
    codes = {i["code"] for i in v2.issues}
    assert {"line_item_arithmetic"} <= codes


def test_validation_flags_image_without_text():
    v = validate_extraction(_ext(), "", verify_against_source=False, today=date(2026, 2, 1))
    assert "unverifiable_source" in {i["code"] for i in v.issues}


# ----------------------------------------------------------------- policy
@pytest.mark.parametrize(
    ("kwargs", "status", "reason"),
    [
        ({"confidence": 0.95, "account_code": "6300", "injection_flags": []}, "auto_approved", None),
        ({"confidence": 0.5, "account_code": "6300", "injection_flags": []}, "needs_review", "low_confidence"),
        ({"confidence": 0.99, "account_code": "BOGUS", "injection_flags": []}, "needs_review", "invalid_account"),
        ({"confidence": 0.99, "account_code": "6300", "injection_flags": ["ignore_instructions"]}, "needs_review",
         "injection_suspected"),
        ({"confidence": None, "account_code": None, "injection_flags": []}, "needs_review", "ai_unavailable"),
        ({"confidence": 0.99, "account_code": "9999", "injection_flags": []}, "needs_review", "uncategorized"),
    ],
)
def test_policy(kwargs, status, reason):
    d = decide(valid_codes={"6300", "9999"}, threshold=0.8, **kwargs)
    assert d.status == status
    if reason:
        assert reason in d.reasons


# ------------------------------------------------------- dupes & matching
def _t(id_, d, desc, cents, ref=None):
    return Transaction(id=id_, date=d, description=desc, vendor=None, amount_cents=cents, reference=ref)


def test_duplicate_score():
    a = _t(1, date(2026, 1, 1), "STAPLES 00321", -4599)
    assert duplicate_score(a, _t(2, date(2026, 1, 1), "STAPLES 00321", -4599), 3) == 1.0
    assert duplicate_score(a, _t(3, date(2026, 1, 2), "STAPLES STORE 321", -4599), 3) >= 0.8
    assert duplicate_score(a, _t(4, date(2026, 1, 1), "UBER TRIP", -4599), 3) < 0.8
    assert duplicate_score(a, _t(5, date(2026, 1, 1), "STAPLES 00321", -4600), 3) == 0
    assert duplicate_score(a, _t(6, date(2026, 1, 20), "STAPLES 00321", -4599), 3) == 0


def test_score_pair_exact_and_tolerance():
    doc = Document(id=1, vendor="Swift Courier Co", total_cents=8450, doc_date=date(2026, 11, 10),
                   direction="expense", invoice_number="SC-554")
    exact = score_pair(_t(1, date(2026, 11, 12), "SWIFT COURIER CO", -8450), doc, 45)
    near = score_pair(_t(2, date(2026, 11, 12), "SWIFT COURIER CO", -8650), doc, 45)
    wrong_dir = score_pair(_t(3, date(2026, 11, 12), "SWIFT COURIER CO", 8450), doc, 45)
    far = score_pair(_t(4, date(2026, 11, 12), "SWIFT COURIER CO", -20000), doc, 45)
    assert exact.amount_diff == 0 and exact.score > near.score and near.amount_diff == 200
    assert wrong_dir is None and far is None


# ---------------------------------------------------------------- reports
def test_pnl_integrity_property(db):
    """net income must equal the signed sum of posted P&L transactions, to the cent."""
    rng = random.Random(7)
    accounts = {a.code: a for a in db.query(Account)}
    rev = [a for a in accounts.values() if a.type == "revenue"]
    exp = [a for a in accounts.values() if a.type in ("expense", "cogs")]
    expected = 0
    for i in range(500):
        is_rev = rng.random() < 0.3
        acc = rng.choice(rev if is_rev else exp)
        cents = rng.randint(1, 500_000) * (1 if is_rev else -1)
        if rng.random() < 0.05:
            cents = -cents  # refunds / reversals
        status = rng.choice(["auto_approved", "approved", "approved", "needs_review", "rejected"])
        db.add(Transaction(source="manual", date=date(2026, 1 + i % 12, 1 + i % 28), description=f"t{i}",
                           amount_cents=cents, account_id=acc.id, status=status))
        if status in ("auto_approved", "approved"):
            expected += cents
    db.flush()
    p = profit_and_loss(db)
    assert p["net_income_cents"] == expected
    assert p["net_income_cents"] == p["total_revenue_cents"] - p["total_cogs_cents"] - p["total_expenses_cents"]
    assert p["total_revenue_cents"] == sum(r["total_cents"] for r in p["revenue"])
    assert all(isinstance(v, int) for v in (p["net_income_cents"], p["gross_profit_cents"]))


def test_pnl_period_filter(db):
    acc = db.query(Account).filter_by(code="4000").one()
    for d, c in ((date(2026, 1, 15), 1000), (date(2026, 2, 15), 2000)):
        db.add(Transaction(source="manual", date=d, description="x", amount_cents=c, account_id=acc.id,
                           status="approved"))
    db.flush()
    assert profit_and_loss(db, date(2026, 2, 1), date(2026, 2, 28))["total_revenue_cents"] == 2000


# ---------------------------------------------------------------- exports
def test_csv_formula_injection_is_neutralised():
    assert safe_cell("=HYPERLINK(\"http://x\")") == "'=HYPERLINK(\"http://x\")"
    assert safe_cell("@SUM(A1)") == "'@SUM(A1)"
    assert safe_cell("Normal") == "Normal"
    out = to_csv(("T", ["a"], [["=1+1"]])).decode("utf-8-sig")
    assert "'=1+1" in out
