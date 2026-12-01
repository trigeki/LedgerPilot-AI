# LedgerPilot AI — Implementation Plan

This document was written **before** implementation began and is kept updated as
phases complete. Status markers reflect what was actually built and tested; see
[`docs/DEVELOPMENT_LOG.md`](DEVELOPMENT_LOG.md) for the per-phase test record.

## 1. Goals

Show how AI can reduce manual bookkeeping work for a small business **without
giving up accuracy, transparency or human oversight**:

* AI *interprets* documents (what vendor? which account?).
* Deterministic code *computes* everything authoritative (totals, P&L,
  reconciliation, duplicate scores).
* Every AI recommendation is explained, scored, audited and — when uncertain —
  routed to a person.

## 2. Architecture overview

```
 Browser ──► Next.js (App Router, TS, Tailwind)  ──/api/* rewrite──►  FastAPI (Python)
                                                                       │
            ┌──────────────────────────────────────────────────────────┤
            │ Ingestion: CSV parser · PDF/text extraction · file sniffing
            │ AI layer:  provider abstraction (mock | openai | anthropic | local)
            │            prompt-injection guard · schema validation · usage meter
            │ Deterministic engine: validation · categorisation policy
            │            duplicates · reconciliation · reports · exports
            │ Audit:     append-only, hash-chained event log
            └──────────────► SQLite (SQLAlchemy 2.x; Postgres-ready)
```

See [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) for the full diagram and data flow.

## 3. Architectural decisions (ADRs, abbreviated)

| # | Decision | Rationale |
|---|----------|-----------|
| ADR-1 | Financial logic in Python/FastAPI, UI in Next.js | Python's `Decimal`, `openpyxl`, `pypdf` and pytest are a strong fit for financial processing; Next.js gives a typed, fast UI. |
| ADR-2 | Money stored as **integer cents**, computed with `Decimal` | Eliminates float rounding errors; totals are exact and reproducible. |
| ADR-3 | LLM returns *extractions & classifications only*; totals are computed in code | Requirement: the model must never produce authoritative figures. Reports never read model-produced totals. |
| ADR-4 | Structured output validated by **Pydantic** schemas; category must be in the chart-of-accounts allowlist | Malformed or out-of-policy output is rejected, retried once, then routed to review. |
| ADR-5 | Provider abstraction calls vendor REST APIs via `httpx` | Keeps the contract explicit, avoids SDK churn, and makes the HTTP layer mockable in tests. OpenAI-compatible local servers (Ollama, LM Studio, vLLM) reuse the OpenAI adapter. |
| ADR-6 | Deterministic **mock provider** is the default | Runs the whole app, tests, CI and evaluation without API keys or charges. |
| ADR-7 | Confidence = model confidence × deterministic evidence | Model self-reports are not trusted alone; failed validation or injection signals cap confidence and force review. |
| ADR-8 | Untrusted-document handling: delimiting, heuristic injection scanner, no tool access, output allowlists | Defence-in-depth against prompt injection in uploaded files. |
| ADR-9 | Append-only **hash-chained** audit log | Tamper-evident history of AI suggestions, human corrections and processing events. |
| ADR-10 | SQLite for local dev via SQLAlchemy | Zero-setup locally, switchable to Postgres through `DATABASE_URL`. |
| ADR-11 | Optional bearer-token API auth, CORS allowlist, upload size/type limits | Reasonable single-tenant defaults; multi-user auth is on the roadmap. |

## 4. Phases

| Phase | Scope | Exit criteria | Status |
|-------|-------|---------------|--------|
| 0 | Plan, ADRs, backlog, acceptance criteria | This document | ✅ done |
| 1 | Backend foundation: config, DB models, chart of accounts, audit log, health API | Unit tests pass | ✅ done |
| 2 | AI layer: provider abstraction, mock/OpenAI/Anthropic/local adapters, schemas, injection guard, usage tracking | Provider tests with mocked HTTP pass | ✅ done |
| 3 | Ingestion & processing: uploads, CSV/PDF parsing, extraction, validation, categorisation, review queue | API tests pass | ✅ done |
| 4 | Duplicate detection, reconciliation, P&L, CSV/XLSX export, demo mode | Unit + API tests pass | ✅ done |
| 5 | Evaluation framework (≥100 labelled synthetic transactions) and results | `python -m evaluation.run_eval` produces a report | ✅ done |
| 6 | Frontend: dashboard, upload, transactions, review, reconciliation, reports, audit, settings | Type-check, lint, unit tests, production build pass | ✅ done |
| 7 | Docker, CI, docs, screenshots, compliance review | `docker compose` config valid; CI workflow present; screenshots captured from the running app | ✅ done (image build not verified locally; no Docker daemon) |

## 5. Backlog

Priorities: **P0** = required for v0.1, **P1** = should have, **P2** = roadmap.

| ID | Item | Priority |
|----|------|----------|
| B-01 | Dashboard KPIs: revenue, expenses, net income, txn count, open review items | P0 |
| B-02 | Upload receipts/invoices (PDF, TXT, PNG/JPG) and bank CSV | P0 |
| B-03 | AI extraction: vendor, date, amounts, tax, invoice #, line items | P0 |
| B-04 | Configurable chart of accounts (CRUD) | P0 |
| B-05 | Categorisation with confidence + explanation | P0 |
| B-06 | Human review queue: approve / correct / reject | P0 |
| B-07 | Duplicate & inconsistent-amount detection | P0 |
| B-08 | Bank ↔ document matching | P0 |
| B-09 | Reconciliation report: matched / unmatched / unresolved | P0 |
| B-10 | P&L report; CSV + Excel export | P0 |
| B-11 | Audit trail (AI recs, corrections, events) | P0 |
| B-12 | Demo mode with synthetic data & sample invoices | P0 |
| B-13 | Token, latency and cost tracking | P0 |
| B-14 | Prompt-injection defences | P0 |
| B-15 | Evaluation harness + published results | P0 |
| B-16 | Data export & full data deletion endpoint | P1 |
| B-17 | Optional API bearer token | P1 |
| B-18 | Multi-user auth & roles (bookkeeper / approver) | P2 |
| B-19 | OCR for scanned images without a vision model | P2 |
| B-20 | Double-entry journal & balance sheet | P2 |
| B-21 | Bank feed integrations (Plaid etc.) | P2 |
| B-22 | Postgres + Alembic migrations | P2 |

## 6. Acceptance criteria (v0.1)

1. With no API key configured, `docker compose up` (or the local dev commands)
   starts the app, and **Load demo data** populates the dashboard.
2. Uploading a bank CSV creates one transaction per valid row; malformed rows are
   reported with their row number and do not abort the import.
3. Uploading a text-based PDF/TXT invoice yields a document with extracted fields;
   if extracted totals do not reconcile (subtotal + tax ≠ total, or the total is
   not present in the source text) the document is flagged and sent to review.
4. Every categorisation stores: account, confidence (0–1), explanation, provider,
   model. Confidence below the configured threshold ⇒ review queue.
5. A model response that fails schema validation, names an account outside the
   chart, or times out never creates an auto-approved record.
6. Text containing an injection attempt is flagged, never auto-approved, and the
   flag is recorded in the audit log.
7. Report totals are computed exclusively from stored integer-cent amounts.
   P&L net income == revenue − expenses to the cent (property-tested).
8. Reconciliation reports classify every bank transaction as matched, unmatched
   or unresolved, and every document as matched or unmatched.
9. Exports open in Excel (XLSX) and parse as CSV, with totals equal to the API.
10. Every AI suggestion, human correction and import is in the hash-chained
    audit log, and chain verification passes.
11. Evaluation runs on ≥100 labelled synthetic transactions and reports measured
    metrics against stated targets (pass/fail shown honestly).
12. Backend and frontend test suites and the production build pass in CI.

## 7. Acceptance-criteria status (v0.1)

| # | Status | Evidence |
|---|---|---|
| 1 | ✅ local dev · ⚠️ Docker unverified | E2E run against local servers; `docker compose config` validates; the CI `docker` job builds the images |
| 2 | ✅ | `test_csv_signed_amounts_and_row_errors`, `test_csv_import_categorises_routes_and_flags_duplicates` |
| 3 | ✅ | `test_pdf_invoice_extraction_and_validation`, `test_inconsistent_invoice_goes_to_review` |
| 4 | ✅ | `test_policy`, API tests |
| 5 | ✅ | `test_ai_outage_routes_to_review`, `test_out_of_chart_account_is_rejected`, `test_service_rejects_malformed_output` |
| 6 | ✅ | `test_injection_document_is_never_auto_approved`; evaluation injection recall 100% |
| 7 | ✅ | `test_pnl_integrity_property` (500 random transactions); evaluation report-integrity checks |
| 8 | ✅ | `test_demo_reconciliation_exports_and_reset` (matched + unresolved + unmatched = all bank lines) |
| 9 | ✅ | XLSX net income equals API value (test + evaluation) |
| 10 | ✅ | `test_audit_chain_detects_tampering`; E2E chain verification |
| 11 | ✅ | `docs/EVALUATION.md` (one target fails and is reported as failing) |
| 12 | ✅ locally | All suites pass locally; CI has not yet been run on GitHub |
