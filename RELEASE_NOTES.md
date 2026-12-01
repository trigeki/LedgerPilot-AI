# Release notes

## v0.1.0: release candidate (not yet released)

> **Status: release candidate, awaiting owner approval.** This version has not been published. See
> [PRE_RELEASE_AUDIT.md](PRE_RELEASE_AUDIT.md) for the audit outcome and the open items that need human review.

First public version of LedgerPilot AI: open-source, AI-assisted bookkeeping where AI interprets documents,
deterministic code computes every number, and people review anything uncertain.

### Features
* Dashboard: revenue, expenses, net income, transaction count, open review items, monthly chart, AI usage.
* Uploads: bank CSV (signed or debit/credit columns), PDF, TXT, PNG/JPG/WEBP.
* AI extraction of vendor, date, invoice number, subtotal, tax, total and line items, schema-validated.
* Categorisation against an editable chart of accounts, with confidence, explanation and reviewer memory.
* Review queue: approve, correct or reject, with reasons.
* Deterministic validation of extracted amounts against the source document.
* Duplicate and inconsistent-amount detection; bank ↔ document reconciliation (matched / unresolved / unmatched).
* Cash-basis P&L; CSV and Excel exports with formula-injection protection.
* Hash-chained audit trail with verification.
* Providers: `mock` (offline default), `openai`, `anthropic`, `local` (OpenAI-compatible).
* Token, latency and cost metering. Demo mode with synthetic data. Full data export and deletion.

### Hardening from the pre-release audit
* **Fixed (High):** concurrent requests could fork the audit hash chain. SQLite writes are now serialised.
* **Fixed (High):** a compromised model could get a fabricated total auto-approved by planting the number in the
  document. A new independent cross-check against the printed total closes this, and injection patterns were
  broadened.
* **Fixed (High):** CI type-check failed on clean checkouts.
* **New:** optional sign-in gate (`APP_USERNAME`/`APP_PASSWORD`), with the API token injected server-side.
* **New:** `BUSINESS_NAME` setting so the AI can tell sales invoices from bills; `BASE_CURRENCY` guard against
  cross-currency matching and posting.
* **Fixed:** oversized uploads are rejected before buffering; malformed or bomb PDFs return 422 instead of 500.
* **Fixed:** transactions list pagination (it previously stopped at 500 rows).
* **Fixed (accessibility):** keyboard-focusable scroll regions; no horizontal scrolling on phones.
* **New:** axe-core accessibility audit and dependency audits in CI; operations guide with a tested
  backup/restore procedure.

### Verified
83 backend tests (92% coverage), 20 frontend tests, 13/13 E2E checks, 0 axe violations (20 page/viewport
combinations), 0 known dependency vulnerabilities. Docker images build in CI. Full details in
[TEST_RESULTS.md](TEST_RESULTS.md).

### Not verified
Real AI providers against live APIs; `docker compose up` end to end; a manual accessibility audit; an external
penetration test. See [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).

### Upgrade notes
First release, so there is no upgrade path. New environment variables: `BUSINESS_NAME`, `BASE_CURRENCY`,
`APP_USERNAME`, `APP_PASSWORD` (see `.env.example`).
