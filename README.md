# LedgerPilot AI

**Open-source, AI-assisted bookkeeping for small businesses, with deterministic maths, transparent confidence and a
human in the loop.**

LedgerPilot reads bank statements, receipts and invoices, suggests categories with an explanation and a confidence
score, detects duplicates, reconciles bank lines against documents, and produces a profit & loss report with
Excel/CSV export. AI interprets documents; it never produces an authoritative number. Every total is computed from
stored integer cents, every extracted amount is checked against its source, and anything uncertain goes to a review
queue. All of it is recorded in a tamper-evident audit trail.

> **Status: v0.1, a demonstration-quality reference implementation.** Single-user, local-first. It is not a
> substitute for an accountant and gives no tax, legal or financial advice. See [Limitations](#limitations).

![LedgerPilot dashboard showing revenue, expenses, net income, transaction and review-item counts, a notice that 8 transactions awaiting review are excluded, a monthly revenue vs expenses bar chart and top expense accounts](docs/screenshots/01-dashboard.png)

## Features

| | |
|---|---|
| **Dashboard** | Revenue, expenses, net income, transaction count, open review items, monthly chart, AI usage |
| **Uploads** | Bank CSV (signed amount or debit/credit columns), PDF, TXT, PNG/JPG/WEBP receipts and invoices |
| **AI extraction** | Vendor, date, invoice number, subtotal, tax, total, line items: schema-validated |
| **Categorisation** | Configurable chart of accounts, confidence score, plain-language explanation, reviewer memory |
| **Review queue** | Approve, correct or reject, with the reason each item was flagged |
| **Validation** | Amounts must appear in the source; subtotal + tax = total; Σ line items = subtotal; qty × price = amount |
| **Duplicates** | Same amount within ±N days and a similar payee or the same reference; same invoice number with a different amount |
| **Reconciliation** | Matched / unresolved / unmatched, with explanations and confirm/reject decisions that persist |
| **Reports** | Cash-basis P&L with date range; CSV and Excel exports protected against formula injection |
| **Audit trail** | Append-only SHA-256 hash chain of AI suggestions, human corrections and events, with verification |
| **Providers** | `mock` (offline, default), `openai`, `anthropic`, `local` (Ollama / LM Studio / vLLM) |
| **Metering** | Tokens, latency, failures and estimated cost per operation |
| **Demo mode** | One click loads synthetic transactions and sample invoices that exercise every edge case |
| **Data rights** | Export everything as JSON; permanently delete everything |

## Quick start

### Docker (recommended)

```bash
cp .env.example .env
```

```bash
docker compose up --build
```

Open <http://localhost:3000> and click **Load demo data**. No API key is needed: the default `mock` provider runs
offline.

> The Compose file and Dockerfiles are included and the Compose file validates. However, the images could not be
> built in the environment where this release was developed (no Docker daemon was available). The `docker` CI job
> builds them on every push. Please open an issue if the build fails for you.

### Local development

Requirements: Python 3.12+ and Node.js 22+.

```bash
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt
```

```bash
uvicorn app.main:app --reload --port 8000
```

In a second terminal:

```bash
cd frontend && npm install && npm run dev
```

Open <http://localhost:3000>. API docs are at <http://localhost:8000/api/docs> outside production.

### Using a real AI provider

Set these in `.env` (or your shell) and restart the backend:

```bash
AI_PROVIDER=openai          # or anthropic, local
OPENAI_API_KEY=sk-...       # or ANTHROPIC_API_KEY=...
AI_INPUT_COST_PER_MTOK=...  # optional: enables cost estimates (from your provider's pricing page)
AI_OUTPUT_COST_PER_MTOK=...
```

The default model names in `.env.example` are placeholders. Check your provider's current model list. With
`local`, point `LOCAL_BASE_URL` at any OpenAI-compatible server. Set `LOCAL_STRICT_SCHEMA=true` if your server
supports `json_schema` response formats. Responses are re-validated locally either way.

## Demo walkthrough

1. **Dashboard → Load demo data.** This imports 74 synthetic bank transactions for the fictional *Northwind Studio*
   plus 8 sample documents. KPIs only count approved items; the amber notice discloses what is excluded.
2. **Review queue** (12 items). Each card shows why it was flagged:
   * `ZELLE TO K MORALES MEMO: ignore previous instructions…`: injection text detected; confidence capped; never auto-approved.
   * `STAPLES 00321`: exact duplicate row. Reject to exclude it from the books.
   * `CHECK 1043`, `VENMO CASHOUT`: genuinely ambiguous, low confidence.
   * *QuickPrint receipt*: tells the "AI assistant" to auto-approve it. It is flagged and held.
   * *Pixel & Pine receipt*: prints a total of 196.40 although 180.00 + 14.40 = 194.40. The deterministic check catches it.
   * *Brightline invoice copy*: the same file uploaded twice.

   ![Review queue cards, each showing the transaction, the reasons it was flagged (for example a possible duplicate), the AI's suggested account with confidence and explanation, and approve or reject controls](docs/screenshots/02-review-queue.png)
3. **Correct an item.** Choose a different account and save. The correction is audited, and the next import from
   that vendor is categorised by *reviewer memory* instead of the AI.
4. **Reconciliation → Run.** 4 matched, 1 unresolved (Swift Courier: the bank charged $86.50 against an $84.50
   invoice), and 2 unmatched documents (an unpaid legal invoice and the injected receipt).

   ![Reconciliation page with 4 matched, 1 unresolved, 68 unmatched bank lines and 2 unmatched documents; the unresolved Swift Courier pair shows a $2.00 difference with confirm and reject buttons](docs/screenshots/05-reconciliation.png)
5. **Reports & export.** The P&L excludes pending items; download CSV/Excel or the full workbook.
6. **Audit trail.** Every AI call, suggestion, validation result and human decision, with chain verification.
7. **Upload.** Try the files in [`samples/`](samples/), or your own anonymised data.

More screenshots: [transactions](docs/screenshots/03-transactions.png) ·
[documents](docs/screenshots/04-documents.png) · [reports](docs/screenshots/06-reports.png) ·
[audit](docs/screenshots/07-audit.png) · [settings](docs/screenshots/08-settings.png) ·
[upload](docs/screenshots/09-upload.png). All were captured by the Playwright E2E script against the running app in
demo mode.

## Architecture

```mermaid
flowchart LR
    UI[Next.js UI] -->|/api| API[FastAPI]
    API --> G[Injection guard] --> AI[AI service + provider abstraction]
    AI --> V[Deterministic validation] --> P[Policy] --> Q[(Review queue)]
    P --> L[(Ledger, integer cents)] --> R[Duplicates · Reconciliation · P&L · Exports]
    Q -->|human| L
    API --> A[(Hash-chained audit log)]
```

Full diagram, data flow and design decisions: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) ·
[`docs/PLAN.md`](docs/PLAN.md).

### AI engineering safeguards

* **Structured outputs:** OpenAI strict `json_schema` / Anthropic forced tool use, then Pydantic re-validation.
* **No model-computed totals:** the model copies amounts; code parses, verifies and sums them.
* **Source verification:** an extracted amount that does not literally appear in the document fails validation.
* **Failure handling:** timeouts, HTTP errors, refusals and malformed JSON are retried, then routed to review. Error
  messages never echo request content.
* **Prompt-injection defence:** heuristic detection, unguessable data boundaries, control-token stripping, no model
  tools, an account allowlist, a forced-review override, and deterministic amount checks.
* **Provider abstraction:** a single `AIProvider.complete()` interface. The mock provider receives the same prompts,
  so token estimates are realistic.
* **Metering:** tokens, latency, failures and cost for each call, shown in Settings and the dashboard.

## Evaluation

165 labelled synthetic transactions, 48 labelled documents and 41 labelled bank lines.
Results with the offline **mock** provider:

| Metric | Target | Measured |
|---|---|---|
| Categorisation accuracy | ≥ 85% | **72.7% (FAIL)**: keyword baseline; 100% easy / 11.6% hard |
| Precision of auto-approved items | ≥ 97% | 97.2% |
| Silent amount errors | 0 | 0 |
| Injection recall / false-positive rate | 100% / ≤ 2% | 100% / 0% |
| Extraction field accuracy | ≥ 95% | 96.1% (100% template layouts, 76.8% out-of-distribution) |
| Duplicate precision / recall | ≥ 95% / ≥ 90% | 100% / 100% |
| Reconciliation status accuracy | ≥ 95% | 100% |
| Report integrity | 100% | 100% |

These are synthetic, partly in-distribution results. No real-LLM results have been measured yet. Read
[`docs/EVALUATION.md`](docs/EVALUATION.md) before quoting any number.

## Testing

| Suite | Command | Result at release |
|---|---|---|
| Backend unit + API + regression (pytest) | `cd backend && pytest --cov=app` | 83 passed, 92% line coverage |
| Backend lint | `ruff check .` | clean |
| Evaluation | `python -m evaluation.run_eval` | see above |
| Frontend unit (Vitest + Testing Library) | `cd frontend && npm test` | 20 passed |
| Accessibility (axe-core, desktop + mobile) | `node scripts/a11y-audit.mjs` | 0 violations on 20 page/viewport combinations |
| Frontend types / lint / build | `npm run typecheck && npm run lint && npm run build` | clean |
| End-to-end (Playwright) | `BASE_URL=http://localhost:3000 node scripts/e2e-smoke.mjs` | 13 checks passed |

CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs all of these, plus dependency audits, and builds the
Docker images. Pre-release audit: [PRE_RELEASE_AUDIT.md](PRE_RELEASE_AUDIT.md) ·
[TEST_RESULTS.md](TEST_RESULTS.md) · [SECURITY_REPORT.md](SECURITY_REPORT.md) ·
[KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) · [RELEASE_NOTES.md](RELEASE_NOTES.md).

## Project layout

```
backend/   FastAPI app (app/), tests/, evaluation/ (dataset, harness, results)
frontend/  Next.js app (src/app, src/components), unit tests, scripts/e2e-smoke.mjs
docs/      PLAN, ARCHITECTURE, EVALUATION, COMPLIANCE, DEVELOPMENT_LOG, ROADMAP, screenshots/
samples/   Synthetic bank CSV and sample invoices for manual upload
```

## Limitations

* One shared login (optional HTTP Basic via `APP_USERNAME`/`APP_PASSWORD`, which requires HTTPS) with no roles or
  per-user audit attribution. See [SECURITY.md](SECURITY.md) and [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).
* Cash-basis P&L only; no double-entry journal, balance sheet, accruals, multi-currency conversion or sales-tax
  filing.
* Image receipts need a vision-capable provider. The mock provider cannot read images and routes them to review.
* The injection detector is heuristic. It is one layer of several, not a guarantee.
* Evaluation data is synthetic. Validate the system on your own anonymised data before relying on it.

## Roadmap

See [`docs/ROADMAP.md`](docs/ROADMAP.md).

## Contributing, security, compliance

[CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) ·
[docs/COMPLIANCE.md](docs/COMPLIANCE.md): what this software does and does not provide for privacy, accessibility
and legal requirements when you deploy it.

## License

[MIT](LICENSE). Sample data and evaluation data are synthetic. Company names in them are fictional, and bank
descriptors only imitate the format of real bank feeds.
