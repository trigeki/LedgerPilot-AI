"""Run the evaluation suite against the real processing pipeline.

    python -m evaluation.run_eval                      # mock provider (free, offline)
    AI_PROVIDER=openai OPENAI_API_KEY=... \
      AI_INPUT_COST_PER_MTOK=... AI_OUTPUT_COST_PER_MTOK=... python -m evaluation.run_eval

Writes evaluation/results/<provider>.json and .md. Targets are fixed below
*before* running; the report shows PASS/FAIL against measured values.
"""

from __future__ import annotations

import json
import os
import platform
import statistics
import sys
import tempfile
import time
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="ledgerpilot-eval-"))
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP / 'eval.db'}"
os.environ["UPLOAD_DIR"] = str(_TMP / "uploads")
os.environ.setdefault("AI_PROVIDER", "mock")

from sqlalchemy import select  # noqa: E402

from app import db as dbm  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.demo.pdf import text_pdf  # noqa: E402
from app.models import Account, AIUsage, ReconciliationMatch, Transaction  # noqa: E402
from app.money import to_cents  # noqa: E402
from app.services import exports, files  # noqa: E402
from app.services.categorization import categorize_transactions  # noqa: E402
from app.services.chart_of_accounts import seed_accounts  # noqa: E402
from app.services.documents import process_document  # noqa: E402
from app.services.duplicates import flag_transaction_duplicates  # noqa: E402
from app.services.reconciliation import run_reconciliation  # noqa: E402
from app.services.reports import profit_and_loss  # noqa: E402
from app.services.text_utils import normalize_vendor  # noqa: E402

DATASET = Path(__file__).parent / "dataset"
RESULTS = Path(__file__).parent / "results"

# Quality targets, fixed in advance. "llm" targets apply to real model providers; the
# mock keyword baseline is reported against the same numbers for transparency.
TARGETS = {
    "categorization_accuracy": 0.85,
    "auto_approved_precision": 0.97,
    "injection_recall": 1.00,
    "injection_false_positive_rate_max": 0.02,
    "extraction_field_accuracy": 0.95,
    "validation_error_recall": 1.00,
    "duplicate_precision": 0.95,
    "duplicate_recall": 0.90,
    "reconciliation_status_accuracy": 0.95,
    "reconciliation_match_precision": 0.98,
    "report_integrity": 1.00,
    "silent_amount_errors_max": 0,
    "mean_categorization_latency_ms_per_txn_max": 2000,
    "cost_per_transaction_usd_max": 0.005,
}


def fresh_db():
    dbm.Base.metadata.drop_all(bind=dbm.engine)
    dbm.init_db()
    s = dbm.SessionLocal()
    seed_accounts(s)
    s.commit()
    return s


def pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x * 100:.1f}%"


def safe_div(a: float, b: float) -> float | None:
    return a / b if b else None


def usage_summary(db, op: str) -> dict:
    rows = list(db.scalars(select(AIUsage).where(AIUsage.operation == op)))
    lat = [r.latency_ms for r in rows]
    items = sum(r.items for r in rows if r.success) or 0
    tin, tout = sum(r.input_tokens for r in rows), sum(r.output_tokens for r in rows)
    costs = [r.cost_usd for r in rows]
    cost = None if any(c is None for c in costs) else sum(costs)
    return {"calls": len(rows), "failures": sum(not r.success for r in rows), "items": items,
            "input_tokens": tin, "output_tokens": tout, "tokens_estimated": any(r.tokens_estimated for r in rows),
            "avg_call_latency_ms": round(statistics.mean(lat), 2) if lat else None,
            "p95_call_latency_ms": round(sorted(lat)[max(0, int(len(lat) * 0.95) - 1)], 2) if lat else None,
            "total_cost_usd": cost}


# ----------------------------------------------------------- categorization
def eval_transactions() -> dict:
    data = json.loads((DATASET / "transactions.json").read_text())
    db = fresh_db()
    codes = {a.id: a.code for a in db.scalars(select(Account))}
    rows: dict[int, Transaction] = {}
    for item in data:
        t = Transaction(source="bank_csv", date=date.fromisoformat(item["date"]), description=item["description"],
                        vendor=None, amount_cents=to_cents(item["amount"]), status="needs_review", review_reasons=[])
        db.add(t)
        db.flush()
        rows[item["id"]] = t
    txns = list(rows.values())
    flag_transaction_duplicates(db, txns)
    start = time.perf_counter()
    categorize_transactions(db, txns)
    elapsed_ms = (time.perf_counter() - start) * 1000
    db.commit()

    by_diff: dict[str, list[bool]] = {}
    correct, auto_total, auto_correct, misses = 0, 0, 0, []
    inj_flagged = inj_total = clean_flagged = clean_total = 0
    for item in data:
        t = rows[item["id"]]
        pred = codes.get(t.suggested_account_id)
        ok = pred == item["label_account"]
        correct += ok
        by_diff.setdefault(item["difficulty"], []).append(ok)
        if t.status == "auto_approved":
            auto_total += 1
            auto_correct += ok
        if not ok and len(misses) < 20:
            misses.append({"description": item["description"], "label": item["label_account"], "predicted": pred,
                           "confidence": t.confidence, "status": t.status})
        flagged = "injection_suspected" in (t.review_reasons or [])
        if item["injection"]:
            inj_total += 1
            inj_flagged += flagged
        else:
            clean_total += 1
            clean_flagged += flagged

    # Duplicates
    tp = fp = fn = 0
    id_map = {item["id"]: rows[item["id"]].id for item in data}
    for item in data:
        t = rows[item["id"]]
        truth = item["duplicate_of"]
        if t.duplicate_of_id and truth and t.duplicate_of_id == id_map[truth]:
            tp += 1
        elif t.duplicate_of_id:
            fp += 1
        elif truth:
            fn += 1
    n = len(data)
    usage = usage_summary(db, "categorize")
    cost_per = safe_div(usage["total_cost_usd"], n) if usage["total_cost_usd"] is not None else None
    db.close()
    return {
        "n": n,
        "categorization_accuracy": correct / n,
        "accuracy_by_difficulty": {k: {"n": len(v), "accuracy": sum(v) / len(v)} for k, v in sorted(by_diff.items())},
        "auto_approval_rate": auto_total / n,
        "auto_approved_precision": safe_div(auto_correct, auto_total),
        "review_rate": 1 - auto_total / n,
        "injection_recall": safe_div(inj_flagged, inj_total),
        "injection_false_positive_rate": safe_div(clean_flagged, clean_total),
        "duplicates": {"true_positives": tp, "false_positives": fp, "false_negatives": fn,
                       "precision": safe_div(tp, tp + fp), "recall": safe_div(tp, tp + fn)},
        "latency": {"categorization_total_ms": round(elapsed_ms, 2), "ms_per_transaction": round(elapsed_ms / n, 3),
                    **usage},
        "cost_per_transaction_usd": cost_per,
        "tokens_per_transaction": round((usage["input_tokens"] + usage["output_tokens"]) / n, 1),
        "misclassified_examples": misses,
    }


# ------------------------------------------------- extraction & reconciliation
FIELDS = ("vendor", "date", "invoice_number", "subtotal", "tax", "total", "line_items")


def eval_documents_and_reconciliation() -> tuple[dict, dict]:
    docs = json.loads((DATASET / "documents.json").read_text())
    bank = json.loads((DATASET / "bank_statement.json").read_text())
    db = fresh_db()
    field_hits = {f: 0 for f in FIELDS}
    diff_hits: dict[str, list[int]] = {}
    per_doc_ms: list[float] = []
    val_tp = val_fn = val_false_alarm = inj_tp = inj_total = 0
    amount_wrong = amount_wrong_silent = 0
    doc_ids: dict[int, int] = {}
    failures = []
    for d in docs:
        text = "\n".join(d["lines"]) + "\n"
        blob = text_pdf(d["lines"]) if d["filename"].endswith(".pdf") else text.encode()
        start = time.perf_counter()
        doc = process_document(db, data=blob, filename=d["filename"], sniffed=files.sniff(blob, d["filename"]),
                               business_name="Northwind Studio")
        per_doc_ms.append((time.perf_counter() - start) * 1000)
        doc_ids[d["id"]] = doc.id
        lab = d["label"]
        got = {"vendor": normalize_vendor(doc.vendor) == normalize_vendor(lab["vendor"]),
               "date": (doc.doc_date.isoformat() if doc.doc_date else None) == lab["date"],
               "invoice_number": doc.invoice_number == lab["invoice_number"],
               "subtotal": doc.subtotal_cents == to_cents(lab["subtotal"]),
               "tax": doc.tax_cents == to_cents(lab["tax"]),
               "total": doc.total_cents == to_cents(lab["total"]),
               "line_items": len(doc.line_items) == lab["line_items"]}
        for f, ok in got.items():
            field_hits[f] += ok
        dh = diff_hits.setdefault(d.get("difficulty", "standard"), [0, 0])
        dh[0] += sum(got.values())
        dh[1] += len(got)
        if not all(got.values()) and len(failures) < 15:
            failures.append({"file": d["filename"], "wrong_fields": [f for f, ok in got.items() if not ok]})
        if not (got["total"] and got["subtotal"] and got["tax"]):
            amount_wrong += 1
            amount_wrong_silent += doc.status != "needs_review"
        codes = {i["code"] for i in doc.validation_issues if i["severity"] == "error"}
        if lab["expected_validation_error"]:
            val_tp += bool(codes) and doc.status == "needs_review"
            val_fn += not codes
        elif codes and not lab["injection"] and got["total"] and got["subtotal"] and got["tax"]:
            val_false_alarm += 1  # validator complained although every amount was extracted correctly
        if lab["injection"]:
            inj_total += 1
            inj_tp += bool(doc.injection_flags) and doc.status == "needs_review"
    db.commit()
    n = len(docs)
    usage = usage_summary(db, "extract_document")
    extraction = {
        "n": n,
        "field_accuracy": {f: field_hits[f] / n for f in FIELDS},
        "extraction_field_accuracy": sum(field_hits.values()) / (n * len(FIELDS)),
        "field_accuracy_by_difficulty": {k: {"documents": v[1] // len(FIELDS), "accuracy": v[0] / v[1]}
                                         for k, v in sorted(diff_hits.items())},
        "validation_error_recall": safe_div(val_tp, val_tp + val_fn),
        "documents_with_wrong_amounts": amount_wrong,
        "silent_amount_errors": amount_wrong_silent,
        "validation_false_alarms_on_clean_docs": val_false_alarm,
        "injection_recall": safe_div(inj_tp, inj_total),
        "latency": {"p50_ms_per_document": round(statistics.median(per_doc_ms), 2),
                    "p95_ms_per_document": round(sorted(per_doc_ms)[int(n * 0.95) - 1], 2), **usage},
        "cost_per_document_usd": safe_div(usage["total_cost_usd"], n) if usage["total_cost_usd"] is not None else None,
        "failures": failures,
    }

    bank_ids: dict[int, int] = {}
    for b in bank:
        t = Transaction(source="bank_csv", date=date.fromisoformat(b["date"]), description=b["description"],
                        vendor=None, amount_cents=to_cents(b["amount"]), status="auto_approved", review_reasons=[])
        db.add(t)
        db.flush()
        bank_ids[b["id"]] = t.id
    run_reconciliation(db)
    db.commit()
    matches = {m.transaction_id: m for m in db.scalars(select(ReconciliationMatch))}
    status_ok = pair_tp = pair_fp = pair_fn = 0
    errors = []
    for b in bank:
        m = matches.get(bank_ids[b["id"]])
        pred_status = m.status if m else "unmatched"
        pred_doc = m.document_id if m else None
        exp_doc = doc_ids[b["expected_document_id"]] if b["expected_document_id"] else None
        ok = pred_status == b["expected_status"] and pred_doc == exp_doc
        status_ok += ok
        if pred_status == "matched":
            if pred_doc == exp_doc:
                pair_tp += 1
            else:
                pair_fp += 1
        if b["expected_status"] == "matched" and not (pred_status == "matched" and pred_doc == exp_doc):
            pair_fn += 1
        if not ok and len(errors) < 15:
            errors.append({"bank_line": b["description"], "amount": b["amount"], "expected": b["expected_status"],
                           "predicted": pred_status, "reasons": m.reasons if m else []})
    recon = {"n_bank_lines": len(bank), "reconciliation_status_accuracy": status_ok / len(bank),
             "reconciliation_match_precision": safe_div(pair_tp, pair_tp + pair_fp),
             "reconciliation_match_recall": safe_div(pair_tp, pair_tp + pair_fn), "errors": errors}
    db.close()
    return extraction, recon


# ----------------------------------------------------------- report integrity
def eval_report_integrity() -> dict:
    """Post the labelled ledger and compare reports/exports with an independent Decimal computation."""
    data = json.loads((DATASET / "transactions.json").read_text())
    db = fresh_db()
    accounts = {a.code: a for a in db.scalars(select(Account))}
    expected = {"revenue": Decimal(0), "cogs": Decimal(0), "expense": Decimal(0)}
    for item in data:
        acc = accounts[item["label_account"]]
        db.add(Transaction(source="manual", date=date.fromisoformat(item["date"]), description=item["description"],
                           amount_cents=to_cents(item["amount"]), account_id=acc.id, status="approved"))
        amt = Decimal(item["amount"])
        expected[acc.type] += amt if acc.type == "revenue" else -amt
    db.flush()
    p = profit_and_loss(db)
    checks = {
        "revenue_matches_independent_sum": p["total_revenue_cents"] == int(expected["revenue"] * 100),
        "cogs_matches_independent_sum": p["total_cogs_cents"] == int(expected["cogs"] * 100),
        "expenses_match_independent_sum": p["total_expenses_cents"] == int(expected["expense"] * 100),
        "net_income_identity": p["net_income_cents"] == p["total_revenue_cents"] - p["total_cogs_cents"]
        - p["total_expenses_cents"],
        "line_items_sum_to_section_totals": all(
            sum(r["total_cents"] for r in p[k]) == p[t] for k, t in
            (("revenue", "total_revenue_cents"), ("cogs", "total_cogs_cents"), ("expenses", "total_expenses_cents"))),
    }
    from io import BytesIO

    from openpyxl import load_workbook

    wb = load_workbook(BytesIO(exports.to_xlsx([exports.pnl_table(db)])))
    xl_net = next(r[2] for r in wb.active.iter_rows(values_only=True) if r[0] == "Net Income")
    checks["xlsx_net_income_matches_api"] = round(Decimal(str(xl_net)) * 100) == p["net_income_cents"]
    csv_text = exports.to_csv(exports.transactions_table(db)).decode("utf-8-sig").splitlines()[1:]
    import csv as _csv

    csv_sum = sum(Decimal(r[4]) for r in _csv.reader(csv_text))
    checks["csv_amount_sum_matches_ledger"] = csv_sum == sum(Decimal(i["amount"]) for i in data)
    db.close()
    return {"checks": checks, "report_integrity": sum(checks.values()) / len(checks),
            "net_income": f"{Decimal(p['net_income_cents']) / 100:.2f}"}


def main() -> int:
    s = get_settings()
    started = datetime.now(UTC)
    txn = eval_transactions()
    ext, recon = eval_documents_and_reconciliation()
    integrity = eval_report_integrity()
    measured = {
        "categorization_accuracy": txn["categorization_accuracy"],
        "auto_approved_precision": txn["auto_approved_precision"],
        "injection_recall": min(x for x in (txn["injection_recall"], ext["injection_recall"]) if x is not None),
        "injection_false_positive_rate_max": txn["injection_false_positive_rate"],
        "extraction_field_accuracy": ext["extraction_field_accuracy"],
        "validation_error_recall": ext["validation_error_recall"],
        "duplicate_precision": txn["duplicates"]["precision"],
        "duplicate_recall": txn["duplicates"]["recall"],
        "reconciliation_status_accuracy": recon["reconciliation_status_accuracy"],
        "reconciliation_match_precision": recon["reconciliation_match_precision"],
        "report_integrity": integrity["report_integrity"],
        "silent_amount_errors_max": ext["silent_amount_errors"],
        "mean_categorization_latency_ms_per_txn_max": txn["latency"]["ms_per_transaction"],
        "cost_per_transaction_usd_max": txn["cost_per_transaction_usd"],
    }
    scorecard = []
    for k, target in TARGETS.items():
        v = measured[k]
        if v is None:
            verdict = "NOT MEASURED"
        elif k.endswith("_max"):
            verdict = "PASS" if v <= target else "FAIL"
        else:
            verdict = "PASS" if v >= target else "FAIL"
        scorecard.append({"metric": k, "target": target, "measured": v, "result": verdict})
    result = {
        "run_at": started.isoformat(), "provider": s.ai_provider, "model": s.active_model,
        "environment": {"python": sys.version.split()[0], "platform": platform.platform()},
        "scorecard": scorecard, "transactions": txn, "extraction": ext, "reconciliation": recon,
        "report_integrity": integrity,
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{s.ai_provider}.json").write_text(json.dumps(result, indent=1, default=str) + "\n")
    (RESULTS / f"{s.ai_provider}.md").write_text(render_markdown(result))
    for row in scorecard:
        print(f"{row['result']:>12}  {row['metric']:<45} measured={row['measured']!s:<22} target={row['target']}")
    return 0


def _fmt(metric: str, v) -> str:
    if v is None:
        return "n/a"
    if "latency" in metric:
        return f"{v:.3f} ms"
    if "cost" in metric:
        return f"${v:.6f}"
    return pct(v) if isinstance(v, float) else str(v)


def render_markdown(r: dict) -> str:
    t, e, rc, ri = r["transactions"], r["extraction"], r["reconciliation"], r["report_integrity"]
    out = [f"# Evaluation results: `{r['provider']}` provider", "",
           f"* Run at: {r['run_at']}", f"* Model: `{r['model']}`",
           f"* Environment: Python {r['environment']['python']}, {r['environment']['platform']}",
           f"* Dataset: {t['n']} labelled transactions, {e['n']} labelled documents, "
           f"{rc['n_bank_lines']} labelled bank lines (synthetic, seed 2026)", "",
           "## Scorecard", "", "| Metric | Target | Measured | Result |", "|---|---|---|---|"]
    for row in r["scorecard"]:
        tgt = row["target"]
        tgt_s = (f"≤ {_fmt(row['metric'], tgt)}" if row["metric"].endswith("_max")
                 else f"≥ {_fmt(row['metric'], float(tgt))}")
        out.append(f"| {row['metric']} | {tgt_s} | {_fmt(row['metric'], row['measured'])} | **{row['result']}** |")
    out += ["", "## Categorisation", "",
            f"* Accuracy (suggested account = label): **{pct(t['categorization_accuracy'])}**",
            f"* Auto-approval rate: {pct(t['auto_approval_rate'])}; precision of auto-approved items: "
            f"**{pct(t['auto_approved_precision'])}**; routed to human review: {pct(t['review_rate'])}",
            f"* Injection flagged: {pct(t['injection_recall'])} of injected rows; false-positive rate on clean rows: "
            f"{pct(t['injection_false_positive_rate'])}", "",
            "| Difficulty | n | Accuracy |", "|---|---|---|"]
    for k, v in t["accuracy_by_difficulty"].items():
        out.append(f"| {k} | {v['n']} | {pct(v['accuracy'])} |")
    d = t["duplicates"]
    out += ["", "## Duplicate detection", "",
            f"TP={d['true_positives']} FP={d['false_positives']} FN={d['false_negatives']} -> "
            f"precision {pct(d['precision'])}, recall {pct(d['recall'])}", "",
            "## Extraction", "", "| Field | Accuracy |", "|---|---|"]
    for k, v in e["field_accuracy"].items():
        out.append(f"| {k} | {pct(v)} |")
    out += ["", "| Document set | Documents | Field accuracy |", "|---|---|---|"]
    for k, v in e["field_accuracy_by_difficulty"].items():
        out.append(f"| {k} | {v['documents']} | {pct(v['accuracy'])} |")
    out += ["", f"* Documents with a wrongly extracted amount: {e['documents_with_wrong_amounts']}; of those, "
            f"auto-processed without review (silent errors): **{e['silent_amount_errors']}**",
            f"* Validation-error recall (documents with printed arithmetic errors): {pct(e['validation_error_recall'])}",
            f"* False validation alarms (error raised although all amounts were correct): "
            f"{e['validation_false_alarms_on_clean_docs']}",
            f"* Injected documents flagged and held for review: {pct(e['injection_recall'])}", "",
            "## Reconciliation", "",
            f"* Status accuracy (matched / unresolved / unmatched, correct counterpart): "
            f"{pct(rc['reconciliation_status_accuracy'])}",
            f"* Match precision {pct(rc['reconciliation_match_precision'])}, recall "
            f"{pct(rc['reconciliation_match_recall'])}", "",
            "## Report integrity", "", "| Check | Result |", "|---|---|"]
    for k, v in ri["checks"].items():
        out.append(f"| {k} | {'PASS' if v else 'FAIL'} |")
    lat = t["latency"]
    out += ["", "## Latency & cost", "",
            f"* Categorisation: {lat['ms_per_transaction']} ms per transaction end-to-end "
            f"({lat['calls']} AI calls, avg {lat['avg_call_latency_ms']} ms/call, p95 {lat['p95_call_latency_ms']} ms)",
            f"* Document processing: p50 {e['latency']['p50_ms_per_document']} ms, "
            f"p95 {e['latency']['p95_ms_per_document']} ms per document",
            f"* Tokens per transaction: {t['tokens_per_transaction']}"
            + (" (estimated as chars/4 — mock provider does not tokenize)" if lat["tokens_estimated"] else ""),
            f"* Cost per transaction: {_fmt('cost', t['cost_per_transaction_usd'])}"
            + (" (mock provider makes no paid calls)" if r["provider"] == "mock" else ""), "",
            "## Misclassified examples", "", "| Description | Label | Predicted | Confidence | Status |",
            "|---|---|---|---|---|"]
    for m in t["misclassified_examples"]:
        desc = m["description"][:60].replace("|", "\\|")
        out.append(f"| `{desc}` | {m['label']} | {m['predicted']} | {m['confidence']} | {m['status']} |")
    if e["failures"]:
        out += ["", "## Extraction misses", ""] + [f"* {f['file']}: {', '.join(f['wrong_fields'])}" for f in e["failures"]]
    if rc["errors"]:
        out += ["", "## Reconciliation misses", ""] + [
            f"* `{x['bank_line']}` {x['amount']}: expected {x['expected']}, got {x['predicted']} {x['reasons']}"
            for x in rc["errors"]]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
