# Pre-release audit: LedgerPilot AI v0.1.0

| | |
|---|---|
| Audit date | 2026-12-01 |
| Checklist | [PRE_RELEASE_CHECKLIST.md](PRE_RELEASE_CHECKLIST.md). It did not exist before this audit; it was written from the owner's standing 20-point checklist and the requested review areas, and should itself be reviewed. |
| Commit audited | `main` at the commit containing this file (repository `trigeki/LedgerPilot-AI`, **private**) |
| Supporting reports | [SECURITY_REPORT.md](SECURITY_REPORT.md) · [TEST_RESULTS.md](TEST_RESULTS.md) · [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) · [RELEASE_NOTES.md](RELEASE_NOTES.md) |
| Auditor | AI coding assistant. Not a lawyer, accessibility specialist or penetration tester. Items marked ⚖️ require qualified human review. |

## Decision

**NOT RELEASED. The release candidate is ready for owner review.**

| Gate (from the checklist) | State |
|---|---|
| No open Critical defects | ✅ none found |
| No open High security vulnerabilities | ✅ 3 High found and fixed with re-tests (AUD-01, AI-01, SEC-01); 0 open |
| No FAIL in core functionality (F1–F3) | ✅ |
| No FAIL in an applicable compliance requirement | ✅ no FAIL, but **8 legal/accessibility items are NOT TESTED** pending qualified human review ⚖️ |
| CI passes on the release commit | ✅ run `46723091582` all jobs green (later commits change documentation only; re-confirm CI on the exact commit you release) |
| **Owner's written approval** | ⛔ **pending**. See [Sign-off](#sign-off). |

**Recommendation**
* Eligible for publication as **open-source source code** once CI is green and the owner signs off, with the
  limitations disclosed as they are now.
* **Not "production-ready"** for hosting other people's financial data. That needs at minimum: AI5 (real-model
  evaluation), the ⚖️ legal items, a manual accessibility audit, and resolution or acceptance of SEC-M1/M2.
* The categorisation accuracy target is not met by the only measured provider. Do not describe the product as
  accurate until a real model has been evaluated.

## Defects found and fixed in this audit

| ID | Severity | Area | Defect | Files | Fix verified by |
|---|---|---|---|---|---|
| AUD-01 | **High** | Integrity | Concurrent requests forked the audit hash chain (verify failed at event 152) | `backend/app/db.py` | 80-request concurrency probe → valid (234 events); `test_concurrent_audit_writes_keep_chain_valid` |
| AI-01 | **High** | AI safeguard | Compromised model + number planted in the document → fabricated total auto-approved | `backend/app/services/validation.py`, `app/ai/guard.py`, `app/ai/heuristics.py` | 3 compromised-model tests; evaluation false-positive and false-alarm rates unchanged (0) |
| SEC-01 | **High** (networked) | Access control | No way to protect the UI; `API_TOKEN` unusable from the browser | `frontend/src/proxy.ts`, `.env.example`, `docker-compose.yml` | curl matrix (7 cases) against the production build |
| CI-01 | **High** (release gate) | Deployment | Type-check failed on clean checkout (`LayoutProps`) | `frontend/package.json` | Reproduced and fixed in a clean worktree; CI run 2 frontend ✅ |
| CI-02 | Medium | Deployment | CI E2E job never started: `wait-on` probes with HEAD and `/api/health` answered 405 | `backend/app/main.py`, `.github/workflows/ci.yml` | `curl -I` 405 → now 200; `test_health_and_status`; CI run 3 |
| SEC-02 | Medium | Availability | Oversized upload body buffered before the size check | `backend/app/main.py` | 2 tests (413, 411) |
| SEC-03 | Medium | Robustness | PDF decompression bomb → HTTP 500 | `backend/app/services/files.py` | `test_pdf_decompression_bomb_is_rejected_cleanly` |
| FUN-01 | Medium | Functionality | Invoice direction depended on a hard-coded demo company; prompts didn't name the business | `app/config.py`, `app/ai/prompts.py`, `app/ai/heuristics.py`, `app/services/documents.py` | 2 tests; demo still detects income |
| FUN-02 | Medium | Accuracy | Amounts could be matched or posted across currencies | `app/services/reconciliation.py`, `app/api/routes.py` | 2 tests |
| UX-01 | Medium | Functionality/UX | Transactions list stopped at 500 rows, with no pagination | `frontend/src/components/views/TransactionsView.tsx` | `TransactionsView.test.tsx` (250 rows, 3 pages) |
| A11Y-01 | Medium (axe: serious) | Accessibility | Scrollable regions not keyboard-focusable | `SettingsView.tsx`, `TransactionsView.tsx`, `AuditView.tsx` | axe re-run: 0 violations |
| A11Y-02 | Medium | Accessibility/UX | Horizontal page scroll at 390 px (`/transactions`, `/settings`); root cause `sr-only` elements escaping unpositioned scroll containers | `layout.tsx`, `ui.tsx`, views | axe re-run: no overflow on any route |
| OPS-01 | Medium | Deployment | No backup/restore procedure | `docs/OPERATIONS.md` | Drill executed: online backup → fresh instance, identical data, chain valid |

Audit findings that were **investigated and found not to be defects**: 626 "missing" rows in a 5,000-row
import were malformed rows in my own probe CSV (correctly rejected and counted); a clean-checkout build failure
was caused by my symlinked `node_modules` (CI's clean build passes); an apparent PDF-bomb acceptance was a test
PDF without font resources (nothing was decoded); an apparent E2E failure and an initial accessibility run were
affected by a stale server process (re-run on a fresh server).

## A. Legal, compliance and accessibility

| ID | Requirement | Status | Evidence / reason |
|---|---|---|---|
| A1 | Privacy policy | **NOT TESTED** ⚖️ | `/about` describes stored data, AI processing, provider transfer and data rights. Its factual claims were verified (no cookies or third parties: Playwright; export/delete: tests). Whether it is legally sufficient is a legal question. It is explicitly a software notice, not a privacy policy; operators must publish their own. |
| A2 | Terms & conditions | **NOT TESTED** ⚖️ | The MIT `LICENSE` grants usage rights and disclaims warranty for the source code. No terms of service exist for operating it as a service (operator responsibility). |
| A3 | Cookie policy | **NOT APPLICABLE** | Verified that no cookies are set: Playwright visited all 10 routes, `context.cookies()` = 0. No auth cookies (Basic auth uses headers), no analytics. |
| A4 | Cookie consent | **NOT APPLICABLE** | Same evidence as A3; there is nothing to consent to. |
| A5 | Refund policy | **NOT APPLICABLE** | Nothing is sold; MIT-licensed free software with no payment code. |
| A6 | Form consent | **PASS** | No forms collect personal data about users. The upload page states that only authorised documents may be uploaded and that cloud providers receive content (E2E screenshot `09-upload.png`; `UploadView.tsx`). Delete-all requires typed confirmation (`test_demo_reconciliation_exports_and_reset`). |
| A7 | Data minimisation | **PASS** | Schema review: no user identity fields; AI usage stores counts and latency only (no prompts); source text capped at 20,000 chars; canary test confirms no secrets persisted. |
| A8 | Analytics tracking | **PASS** | Playwright network capture: only `127.0.0.1:3000` contacted; 0 storage keys; no analytics code (`grep` for analytics/gtag/posthog: none). Local AI usage metering is disclosed in the UI. |
| A9 | Third-party embeds | **PASS** | No browser third parties (network capture; CSP `default-src 'self'`). Server-side OpenAI/Anthropic transfer disclosed in `/about`, the upload page, README and SECURITY.md. |
| A10 | Accessibility | **NOT TESTED** (automated portion PASS) ⚖️ | axe-core 4.14.1: 0 violations on 20 page/viewport combinations; keyboard tests (`ReviewCard.test.tsx`, E2E skip-link check). A **manual** audit with assistive technology has not been done, and automated tools catch only part of WCAG. |
| A11 | Alt text | **PASS** | axe `image-alt`, `svg-img-alt` and `role-img-alt` pass; the chart has an SVG `<title>` plus an sr-only data table (`DashboardView.test.tsx` asserts the accessible name); README images have descriptive alt text. |
| A12 | Colour contrast | **PASS** | axe `color-contrast` passes on all 20 combinations (computed from rendered styles). |
| A13 | Keyboard-friendly forms | **PASS** | All controls are native elements; `userEvent` keyboard and selection tests; axe `label` and `scrollable-region-focusable` pass; skip link is the first focusable element (E2E). |
| A14 | Clear button labels | **PASS** | axe `button-name` and `link-name` pass; action-specific labels such as "Save correction & approve" and "Reject (exclude from books)" asserted in tests. |
| A15 | No fake reviews | **PASS** | `grep -ri "testimonial\|rating\|stars"` on README, docs and UI: no testimonials or ratings. |
| A16 | No unsupported claims | **PASS** | Every metric in the README and docs traces to `backend/evaluation/results/mock.json` or TEST_RESULTS.md; the failing metric is reported as failing; screenshots were captured by the E2E script; "not verified" items are labelled. |
| A17 | Business details | **NOT APPLICABLE** (project) | The open-source project offers no service and has no business entity. Operators who host it must add their details (stated in `/about` and COMPLIANCE.md). |
| A18 | Image copyright | **PASS** | Repository images are only screenshots of this app with synthetic data; scaffold SVGs removed; system font stack (no font files). `git ls-files '*.png' '*.svg' '*.ico'` → 9 screenshots + `favicon.ico` from the create-next-app template (MIT). |
| A19 | Applicable local laws | **NOT TESTED** ⚖️ | Candidate regimes identified (GDPR/UK GDPR, CCPA/CPRA, record-retention rules, EU AI Act transparency) in COMPLIANCE.md. Applicability depends on the deployment and needs legal review. |
| A20 | Other legal risks | **NOT TESTED** ⚖️ | Reliance on bookkeeping output for tax filings; professional liability if offered as a service; delete-all vs statutory retention. Disclaimers are present in the UI and README. Legal adequacy is unassessed. |

## B. Additional safeguards

| ID | Requirement | Status | Evidence / reason |
|---|---|---|---|
| B1 | Cybersecurity | **PASS** (with documented open Medium items) | See SECURITY_REPORT.md: 0 open Critical/High; dependency scans 0; secret canary clean; probes and regression tests listed. SEC-M1/M2 accepted with mitigations. |
| B2 | Payment security | **NOT APPLICABLE** | No payment processing (no payment SDKs or endpoints). |
| B3 | Subscription compliance | **NOT APPLICABLE** | No subscriptions or renewals. |
| B4 | AI compliance | **PASS** (disclosure) / ⚖️ regulatory | AI use is disclosed (`/about`, provider shown on the dashboard, "AI suggestion" labels); every suggestion has an explanation and confidence and is audited; humans approve uncertain items. Regulatory classification (e.g. EU AI Act) needs legal review. |
| B5 | Intellectual property | **NOT TESTED** ⚖️ | MIT LICENSE present. Python deps: 63 packages, all permissive or weak-copyleft (MIT, BSD, Apache, PSF; MPL-2.0 `certifi`). npm production deps: 54, including **LGPL-3.0 `libvips` binaries confirmed in the standalone/Docker output** via Next.js's optional `sharp`, and CC-BY-4.0 `caniuse-lite` (build-time). LGPL redistribution obligations for Docker images need review. Brand names of AI providers and synthetic bank descriptors are used descriptively. |
| B6 | User data rights | **PASS** | Export (`/api/data/export`) and permanent delete (`/api/data/reset`) tested in `test_demo_reconciliation_exports_and_reset` (export > 50 records; reset → 0 transactions; chain valid). |
| B7 | Children's privacy | **NOT APPLICABLE** | Business bookkeeping tool, not directed at children; collects no user profile or age data. |
| B8 | Regulatory (financial/tax) | **NOT TESTED** ⚖️ | Not a regulated financial product; outputs are informational with disclaimers. Record-keeping obligations need professional review. |

## C. Engineering review areas

### F. Functionality
| ID | Status | Evidence |
|---|---|---|
| F1 Core flows | **PASS** | All 12 core requirements are covered by passing backend tests (83) and frontend tests (20); mapping in docs/PLAN.md §7. |
| F2 End to end | **PASS** | `e2e-smoke.mjs` 13/13 locally on a fresh production build and in CI run `46723091582` (demo load, review correction, reconciliation, Excel download, audit verify, inconsistent-invoice upload, keyboard). |
| F3 Error handling | **PASS** | Provider outage (mock and real HTTP connection refused) → items routed to review, 201; malformed AI output → review; malformed CSV rows reported per row; bad/bomb PDF → 422; oversize → 413; executable → 422. |

### S. Security: see SECURITY_REPORT.md
| ID | Status | Evidence |
|---|---|---|
| S1 Dependencies | **PASS** | pip-audit 0, npm audit 0 (local and in CI). |
| S2 Secrets | **PASS** | History scan 0 matches; runtime canary absent from responses, logs and DB. |
| S3 Input handling | **PASS** | Upload limits, sniffing, PDF bomb, ReDoS timing and formula injection all probed or tested. |
| S4 Access control | **PASS** (single shared login) | Proxy auth matrix verified; limitations in SEC-M1. |
| S5 Integrity | **PASS** | Tamper detection test; concurrency probe after AUD-01 fix. |
| S6 Transport/headers | **PASS** (headers) / operator TLS | Headers verified on live responses; TLS is the operator's responsibility (OPERATIONS.md) and cannot be tested here. |

### P/U/PF. Privacy, UX, performance
| ID | Status | Evidence |
|---|---|---|
| P1 Privacy | **PASS** | See A7–A9, B6, canary test. |
| U1 UX | **PASS** | Empty, loading and error states unit-tested (`DashboardView.test.tsx`); no mobile overflow (axe run); pagination (UX-01). |
| PF1 Performance | **PASS** (local) | 5,000-row import 6.5 s; API reads ≤ 313 ms; FCP 40–84 ms on localhost (TEST_RESULTS.md). Real-network and real-model latency NOT TESTED. |

### AI. AI safeguards
| ID | Status | Evidence |
|---|---|---|
| AI1 Structured output | **PASS** | Strict schema / forced tool use + Pydantic; malformed-output and out-of-chart-account tests. |
| AI2 No authoritative maths | **PASS** | P&L property test (500 txns, exact cents); report-integrity evaluation 7/7; AI totals cross-checked (AI-01). |
| AI3 Injection resistance | **PASS** | 100% injection recall, 0% false positives on the dataset; 3 compromised-model tests. The detector is acknowledged to be evadable; deterministic layers are the guarantee. |
| AI4 Evaluation | **PASS** (process) | 165 transactions, 48 documents, 41 bank lines; targets fixed in code; 13/14 met; the failure is reported. |
| AI5 Real-provider validation | **NOT TESTED** | No API keys available. Adapters are verified only against mocked HTTP. **Biggest open risk to product claims.** |

### M. Monetisation
| ID | Status | Reason |
|---|---|---|
| M1 | **NOT APPLICABLE** | Free MIT software; no pricing, billing, ads, subscriptions or in-app purchases. Real AI-provider costs fall on the operator and are metered and disclosed. Re-audit if monetised. |

### D. Deployment
| ID | Status | Evidence |
|---|---|---|
| D1 CI | **PASS** | Run 1 (`46721908423`): backend ✅, docker ✅, frontend ❌ (CI-01). Run 2 (`46722253499`, `7b97270`): backend ✅, frontend ✅, docker ✅, e2e ❌ (CI-02, health probe). **Run 3 (`46723091582`, `4ec3a74`): all 4 jobs ✅**: backend (pip-audit, ruff, 83 tests, evaluation), frontend (npm audit, typecheck, lint, 20 tests, build), docker (both images built), e2e (Playwright "All e2e checks passed"; axe "No automated accessibility violations found"). | |
| D2 Containers | **NOT TESTED** (build PASS) | Both images build in CI (docker job ✅ in both runs). `docker compose up` was never executed: no Docker daemon in the audit environment. |
| D3 Configuration | **PASS** | `.env.example` lists every setting with secure defaults (auth vars documented as required for networked use); `docker compose config` validates; frontend bound to 127.0.0.1; backend not published. |
| D4 Backup/recovery | **PASS** | OPS-01 fixed; restore drill executed with identical results. |

## Items requiring qualified human review ⚖️
1. A1/A2/A17/A19/A20/B8: privacy policy, terms, local law, financial and tax record-keeping, liability (**lawyer**).
2. A10: manual WCAG 2.2 AA audit with screen readers, zoom and voice control (**accessibility specialist**).
3. B5: LGPL-3.0 `libvips` in the Docker image; dependency licence compatibility (**licence/IP reviewer**).
4. B4: AI regulatory classification and disclosure duties (**lawyer**).
5. Independent penetration test before handling real third-party data (**security professional**).
6. Review of [PRE_RELEASE_CHECKLIST.md](PRE_RELEASE_CHECKLIST.md) itself, since it was written during this audit (**owner**).

## Sign-off

The initial public release requires the owner's explicit approval. To approve, the owner should confirm that
they have read this audit, accept the open items above (or have them resolved), and then record:

```
Approved for initial public release: ____________________ (name)   Date: __________
Accepted open items: AI5, D2 (run), A10 manual audit, legal items ⚖️, SEC-M1..M3, SEC-L1..L4
```

Until this is completed, the repository stays **private** and nothing is deployed.
