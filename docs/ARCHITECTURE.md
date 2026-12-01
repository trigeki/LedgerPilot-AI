# Architecture

## System diagram

```mermaid
flowchart LR
    U([User / reviewer]) -->|HTTPS| FE[Next.js 16 frontend<br/>App Router · TypeScript · Tailwind]
    FE -->|/api/* rewrite| API[FastAPI backend]

    subgraph Backend["FastAPI backend (Python 3.13)"]
        API --> ING[Ingestion<br/>magic-byte sniffing · CSV parser · PDF text]
        ING --> GUARD[Injection guard<br/>heuristic scan · random boundaries]
        GUARD --> AIS[AI service<br/>retries · Pydantic validation · usage meter]
        AIS --> PROV{{Provider abstraction}}
        PROV --> MOCK[Mock<br/>offline, deterministic]
        PROV --> OAI[OpenAI<br/>strict json_schema]
        PROV --> ANT[Anthropic<br/>forced tool call]
        PROV --> LOC[Local<br/>OpenAI-compatible]
        AIS --> VAL[Deterministic validation<br/>amounts vs source · subtotal+tax=total · line items]
        VAL --> POL[Policy engine<br/>allowlist · threshold · injection override]
        POL --> RQ[(Review queue)]
        POL --> LEDGER[(Ledger)]
        LEDGER --> DUP[Duplicate detection]
        LEDGER --> REC[Reconciliation]
        LEDGER --> REP[P&L · CSV/XLSX export]
        RQ -->|human decision| LEDGER
        AUD[Hash-chained audit log]
    end

    Backend --> DB[(SQLite / SQLAlchemy<br/>integer cents)]
    OAI -.->|HTTPS| OpenAI[(OpenAI API)]
    ANT -.->|HTTPS| Anthropic[(Anthropic API)]
    LOC -.-> Ollama[(Ollama / vLLM / LM Studio)]
```

Every box writes to the audit log: AI calls, categorisations, validation outcomes, duplicate flags, human
decisions, imports, exports and resets.

## The core rule: AI interprets, code calculates

| Concern | Who decides | How |
|---|---|---|
| Vendor, date, invoice #, line-item text | AI | Schema-validated structured output |
| Amounts | AI *copies* them, code *verifies* them | Each amount must appear in the source text; subtotal + tax = total and Σ line items = subtotal are recomputed with integer cents |
| Account | AI *suggests*; policy decides | The code must be in the chart-of-accounts allowlist; confidence must meet the threshold; any injection signal forces review |
| Totals, P&L, reconciliation, duplicates | Code only | SQL + Python `Decimal`/`int`; no model output is read except approved account assignments |
| Approval | Policy or human | Nothing that fails a check is ever auto-approved |

## Request lifecycle: invoice upload

1. `POST /api/uploads`: the size limit is enforced and the type is detected by magic bytes (the extension is not trusted). The file is stored under a random name.
2. Text is extracted (`pypdf`). Encrypted, over-long or malformed PDFs are rejected with a clear error.
3. The injection guard scans the text. Any flags are stored on the document.
4. `AIService.extract_document()` builds a prompt with the text inside an unguessable `<untrusted_document_xxxx>` boundary and calls the configured provider with a strict JSON schema. The response is re-validated with Pydantic. Malformed output and transport failures are retried, then reported. Tokens, latency and cost are recorded in `ai_usage`.
5. `validate_extraction()` checks every amount against the source text and recomputes the arithmetic.
6. `check_document_duplicate()` looks for the same file hash, or the same vendor and invoice number. The same invoice number with a different amount is flagged as `inconsistent_amount`.
7. `decide()` (a pure function) returns `auto_approved` or `needs_review` with machine-readable reasons, and a review item is opened when needed.

## Bank CSV lifecycle

Parse (errors reported per row) → insert as `needs_review` → duplicate scan (same amount, ±N days, similar
payee, or same reference) → **reviewer memory** (vendors a human has already approved are categorised
deterministically) → batched AI categorisation → policy → review queue.

## Reconciliation

Each candidate pair (bank transaction, document) is scored:
`0.5·amount + 0.2·date proximity + 0.3·vendor similarity`. The amount score is 1 for an exact match and 0.5 within
$5 or 2%; anything else is not a candidate. Direction must agree (an expense document pairs with an outflow).
Assignment is greedy and one-to-one. A pair is **matched** only with an exact amount, a score of at least 0.75, and no
near-tied rival. Otherwise it is **unresolved**. Human `confirmed`/`rejected` decisions survive re-runs.

## Data model (simplified)

`accounts` · `transactions` (signed `amount_cents`, `account_id`, `suggested_account_id`, `confidence`,
`explanation`, `status`, `review_reasons`, `injection_flags`, `duplicate_of_id`) · `documents` (+ `line_items`) ·
`review_items` · `reconciliation_matches` · `import_batches` · `ai_usage` · `audit_events` (`prev_hash`, `hash`).

## Why these choices

See the ADR table in [`PLAN.md`](PLAN.md#3-architectural-decisions-adrs-abbreviated).
