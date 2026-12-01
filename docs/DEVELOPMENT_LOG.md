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

## Phase 5: Evaluation framework
* `evaluation/generate_dataset.py` (seed 2026) produces 165 labelled transactions (easy/medium/hard, 12 true duplicates plus hard negatives, 5 injection rows), 48 labelled documents (40 standard plus 8 hand-written out-of-distribution layouts), and 41 bank lines with ground-truth reconciliation links.
* `evaluation/run_eval.py` runs the **real pipeline** against the dataset and writes JSON and Markdown results. Targets were fixed in code before the first run.
* **Mock-provider result:** categorisation accuracy is 72.7%, which **fails** the 85% target: 100% on easy rows, 11.6% on hard rows. All 3 wrong auto-approvals are "HERTZ RENT-A-CAR" categorised as Rent, a keyword trap. The baseline is useful for showing the pipeline and the review gate, not for accuracy.
* **Honesty fixes to the harness during this phase:**
  * The first version contained only documents in the parser's own template format and scored 100%. Added 8 out-of-distribution documents; accuracy on those is 76.8%.
  * Added a *silent amount error* metric: a wrong amount that was not routed to review. Result: 0. Every mis-extracted amount was caught by deterministic validation.
  * Renamed a latency metric mislabelled as p95 (it is a mean).
  * Tightened the definition of "false validation alarm".
* No real-LLM numbers are reported, because no API key was available in the build environment. The harness supports `AI_PROVIDER=openai|anthropic|local`.
* **Tests:** 72 passed.

## Phase 6: Frontend
* Next.js 16.4 (App Router, Cache Components), TypeScript, and Tailwind 4. Pages: dashboard, upload, review queue, transactions, documents, reconciliation, reports & export, audit trail, settings, and the privacy & AI notice.
* The Google-font import from the scaffold was removed, so the UI makes no third-party requests and builds work offline. A CSP and security headers are set in `next.config.ts`.
* **Tests:** Vitest + Testing Library, 19 passed. `tsc --noEmit` and ESLint are clean, and the production build succeeds (11 routes).
* **E2E:** `scripts/e2e-smoke.mjs` (Playwright) drives the running stack: loads the demo, resolves a review item, runs reconciliation, downloads an Excel export, verifies the audit chain, uploads an inconsistent invoice, and checks that the skip link is the first focusable element. All checks pass.
* **Found:** the first E2E run counted table rows from hidden pages. Cache Components keeps visited routes mounted under React `<Activity>`. Switched to role-based locators, which ignore hidden DOM. This was not an app bug.
* Screenshots in `docs/screenshots/` were captured from this E2E run against the real stack in demo mode.

## Phase 7: Packaging, CI, documentation
* Backend and frontend Dockerfiles (non-root users, standalone Next.js output, healthcheck) and Docker Compose (backend not published to the host). `docker compose config` validates.
* **Not verified:** the images were not built in the development environment because no Docker daemon was available. The CI `docker` job builds them.
* The standalone Next.js server was verified locally: it serves pages, proxies `/api`, and sends the CSP header.
* GitHub Actions: backend lint, tests and coverage; offline evaluation with results uploaded as an artefact; frontend typecheck, lint, tests and build; Playwright E2E; Docker build. **The workflow has not yet run on GitHub.**
* Docs: README, ARCHITECTURE (Mermaid), EVALUATION, COMPLIANCE (20-point checklist plus additional safeguards), SECURITY, CONTRIBUTING, ROADMAP, and the MIT licence. A secret scan of the tree found no keys or personal data.
* **Final verification:** backend 72 tests passed (91% coverage), ruff clean; evaluation 13/14 targets met (categorisation accuracy fails, as reported); frontend 19 tests passed, typecheck, lint and build clean; E2E 13/13 checks passed.

## Pre-release audit
* Wrote `PRE_RELEASE_CHECKLIST.md`; none existed. Produced PRE_RELEASE_AUDIT, SECURITY_REPORT, TEST_RESULTS, KNOWN_LIMITATIONS and RELEASE_NOTES.
* Fixed 4 High findings: audit-chain race under concurrency, compromised-model fabricated total, no usable UI authentication, and the CI type-check failing on a clean checkout.
* Fixed 8 Medium findings: upload buffering, PDF bomb 500, hard-coded business direction, cross-currency matching, transaction pagination, two accessibility issues, and the CI health probe. Added a backup/restore procedure (OPS-01).
* Tests: backend 83 (92%), frontend 20, E2E 13/13, axe 0 violations. CI run `46723091582`: all jobs green, including the Docker build.
* The release is **not approved**. It awaits owner sign-off and the items that need qualified human review.
