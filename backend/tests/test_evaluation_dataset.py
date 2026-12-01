import json
from pathlib import Path

from app.services.chart_of_accounts import DEFAULT_ACCOUNTS

DATASET = Path(__file__).resolve().parent.parent / "evaluation" / "dataset"


def test_dataset_has_at_least_100_labelled_transactions():
    txns = json.loads((DATASET / "transactions.json").read_text())
    codes = {a["code"] for a in DEFAULT_ACCOUNTS}
    assert len(txns) >= 100
    assert all(t["label_account"] in codes for t in txns)
    assert len({t["id"] for t in txns}) == len(txns)
    assert sum(1 for t in txns if t["duplicate_of"]) >= 10
    assert sum(1 for t in txns if t["injection"]) >= 5


def test_documents_and_bank_labels_are_consistent():
    docs = json.loads((DATASET / "documents.json").read_text())
    bank = json.loads((DATASET / "bank_statement.json").read_text())
    doc_ids = {d["id"] for d in docs}
    assert len(docs) >= 40
    assert all(b["expected_document_id"] in doc_ids for b in bank if b["expected_document_id"])
    assert {b["expected_status"] for b in bank} == {"matched", "unresolved", "unmatched"}
