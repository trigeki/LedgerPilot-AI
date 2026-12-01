# Development log

The record of what each phase built, what was tested, and what was found and
fixed. Test counts are copied from real runs in the build environment
(Python 3.13, Node 22, Linux).

## Phase 0: Planning
* Wrote `docs/PLAN.md`: architecture, 11 ADRs, a backlog of 22 items, and 12 acceptance criteria.

## Phase 1: Backend foundation
* Config (pydantic-settings), SQLAlchemy models, integer-cent money helpers, default chart of accounts, hash-chained audit log.
* **Tests:** 13 passed (money parsing and rounding; audit tamper detection; secret redaction).
* **Found:** Starlette's TestClient now warns that `httpx` is deprecated in favour of `httpx2`. Added `httpx2` as a dev dependency. The provider code still uses `httpx`.

## Phase 2: AI layer
* Provider abstraction with mock, OpenAI (strict `json_schema`), Anthropic (forced tool call), and local OpenAI-compatible adapters, all calling REST APIs directly via `httpx`.
* Pydantic re-validation of every response, retries with backoff, and token/latency/cost metering. Cost is only computed when the user sets prices; prices are not hard-coded.
* Prompt-injection guard: heuristic scanner, unguessable per-request data boundaries, control-token stripping.
* **Tests:** 35 passed cumulative. HTTP adapters are tested with `httpx.MockTransport`; no real API calls are made.

## Phases 3–4: Processing pipeline, reconciliation, reports
* Upload sniffing (magic bytes), bank CSV parser with per-row errors, PDF text extraction, deterministic validation of extracted amounts, categorisation policy, review queue, duplicate detection, reconciliation, P&L, CSV/XLSX export with formula-injection protection, demo data, data export, and full deletion.
* **Bug found in smoke test:** the Bright Dental payment matched its invoice with a vendor-similarity score of only 0.27. Cause: the vendor name derived from the bank memo is truncated to four words ("Zelle Payment From Bright"). Fix: strip payment-rail prefixes during normalisation and compare against both the vendor and the full description. The pair now matches.
* **Tests:** 70 passed cumulative, including a 500-transaction property test showing P&L net income equals the signed sum of posted transactions to the cent. `ruff check` is clean.
