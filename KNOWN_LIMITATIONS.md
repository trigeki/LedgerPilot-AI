# Known limitations: v0.1.0

Read this before relying on LedgerPilot AI for real records. Every item here is a known gap, not a hypothetical.

## AI quality: unproven on real models
* **No real LLM has been evaluated.** The only measured results are for the offline `mock` keyword baseline.
  Its categorisation accuracy is **72.7%, below the 85% target** (100% on rows with an obvious keyword, 11.6% on
  harder rows). The OpenAI, Anthropic and local adapters are tested only against mocked HTTP responses and have
  **not been called against live APIs**. Real-model accuracy, latency and cost per transaction are unknown until
  someone runs `python -m evaluation.run_eval` with a provider configured.
* **Confident mistakes pass the confidence gate.** In evaluation, "HERTZ RENT-A-CAR" was auto-approved as *Rent*
  (3 times). Review auto-approved items periodically. One human correction teaches reviewer memory.
* **Evaluation data is synthetic** and partly written alongside the parser. Real receipts, scans and bank exports
  will be harder (extraction accuracy on 8 out-of-distribution documents: 76.8%).
* **Prompt-injection detection is heuristic** and can be evaded by new phrasing. Protection relies on the layers
  behind it: deterministic amount checks, account allowlists and human review.
* **Images need a vision-capable provider.** The mock provider cannot read images; such uploads go to review.

## Accounting scope
* Cash-basis profit & loss only. No double-entry journal, balance sheet, trial balance, accruals, payables or
  receivables ageing, or sales-tax/VAT reporting.
* **Single currency.** Documents in another currency are never matched or posted (blocked by design); there is no
  FX conversion.
* Documents posted to the ledger use the invoice date, which mixes cash-basis bank data with document dates.
* No split transactions, transfers between own accounts, or opening balances.
* Bank import supports CSV only (no OFX/QFX/CAMT).

## Security and access
* **One shared login** (optional HTTP Basic). No user accounts, roles, MFA, lockout or logout. The audit log records
  `user`, not *which* user. HTTPS and reverse-proxy rate limiting are mandatory for any networked deployment.
* No application-level rate limiting; authenticated users can trigger paid AI calls without a cap. Set spend limits
  with your provider.
* Data at rest is not encrypted by the app. The audit log is tamper-evident, not tamper-proof.
* CSP permits inline scripts (a Next.js requirement in this setup).
* No independent penetration test has been performed.

## Operations
* SQLite only. Writers are serialised (correct but limited throughput); one 5,000-row import takes ~6.5 s and holds
  the write lock meanwhile. Postgres needs a chain-head lock before it can be supported.
* No schema migrations: back up before upgrading (see `docs/OPERATIONS.md`).
* Uploads are processed synchronously within the request (max 10 MB by default).
* `docker compose up` has **not** been run end to end (the images build in CI; no Docker daemon was available in
  the audit environment).
* "Delete all data" is permanent and may conflict with statutory record-retention duties.

## Accessibility
* An automated axe-core scan reports 0 violations, and keyboard paths are tested. **No manual audit** with screen
  readers, zoom/reflow, high-contrast mode or voice control has been performed.
* Light theme only.

## Legal
* The in-app privacy notice is a description of the software, **not** a privacy policy. There are no terms of
  service. Operators offering LedgerPilot to others must supply both, plus business/contact details, and must
  assess local law (data protection, financial record keeping, AI transparency). Not legal, tax or accounting
  advice.
* The Docker frontend image includes LGPL-3.0 `libvips` binaries (via Next.js's optional `sharp` dependency).
  Redistributing the image carries LGPL obligations; this needs review by someone qualified.
