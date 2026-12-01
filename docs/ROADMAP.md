# Roadmap

Items are ordered by priority. Nothing here is implemented yet unless marked ✅.

## v0.1 (this release)
✅ Dashboard, uploads, AI extraction and categorisation with confidence and explanations, review queue, reviewer
memory, deterministic validation, duplicate detection, reconciliation, P&L, CSV/XLSX export, hash-chained audit
log, demo mode, four provider adapters, usage and cost metering, evaluation harness, Docker, CI.

## v0.2: Make it safe to share
* Multi-user authentication and roles (bookkeeper, approver, read-only) with per-user audit attribution
* Nonce-based CSP; rate limiting; optional encryption at rest
* Postgres support with Alembic migrations
* Publish real-LLM evaluation results (OpenAI, Anthropic, one local model) with cost per transaction

## v0.3: Accounting depth
* Double-entry journal, balance sheet and trial balance
* Accrual basis: open invoices, payables and receivables ageing
* Multi-currency with dated FX rates
* Sales-tax / VAT summaries (informational only)
* Split transactions; transfer detection between own accounts

## v0.4: Ingestion
* OCR fallback for scanned images without a vision model
* OFX/QFX and CAMT.053 bank formats; bank-feed integrations
* Email-in for receipts
* Batch uploads with background processing

## Research
* Calibrating model confidence against measured accuracy (reliability diagrams in the evaluation)
* Embedding-based vendor memory
* An adversarial injection test corpus contributed by the community
