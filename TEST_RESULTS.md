# Test results: v0.1.0 pre-release audit

Every result below comes from a command actually run during the pre-release audit on 2026-12-01. Local runs:
Linux x86_64, Python 3.13.18, Node.js 22.23.5, Chromium (Playwright). CI runs: GitHub Actions `ubuntu-latest`.
Nothing here is estimated or extrapolated. Where something was not run, it says **NOT TESTED**.

## Summary

| Suite | Command | Result |
|---|---|---|
| Backend unit + API + regression | `cd backend && pytest --cov=app` | **83 passed**, 0 failed; 92% line coverage |
| Backend lint (incl. bandit-style `S` rules) | `ruff check .` | **0 issues** |
| Python dependency vulnerabilities | `pip-audit -r requirements.txt` | **0 known vulnerabilities** |
| npm dependency vulnerabilities | `npm audit` (all and `--omit=dev`) | **0 vulnerabilities** |
| Frontend unit (Vitest + Testing Library) | `npm test` | **20 passed**, 0 failed |
| Frontend type-check / lint / build | `npm run typecheck && npm run lint && npm run build` | **pass** (after CI-01 fix, see below) |
| End-to-end (Playwright, real stack) | `node scripts/e2e-smoke.mjs` | **13/13 checks passed** |
| Accessibility (axe-core 4.14.1, WCAG 2.0–2.2 A/AA + best practice) | `node scripts/a11y-audit.mjs` | **0 violations** on 10 pages × 2 viewports; no horizontal overflow at 390 px |
| AI evaluation (mock provider) | `python -m evaluation.run_eval` | **13 of 14 targets met**; categorisation accuracy **FAILS** (72.7% vs 85%) |
| Concurrency probe | 80 parallel writes/exports/uploads | **80/80 succeeded**; audit chain valid (234 events) |
| Secret canary | key planted, provider failure forced | key found in **0** responses, logs or DB files |
| Backup/restore drill | online backup → restore on fresh instance | **identical** counts; audit chain valid |
| GitHub Actions CI (run 1, commit `6791e06`) | push to private repo | backend ✅ · docker ✅ · frontend ❌ (CI-01) · e2e skipped |
| GitHub Actions CI (run 2, commit `7b97270`) | push to private repo | backend ✅ · frontend ✅ · docker ✅ · e2e ❌ (CI-02) |
| GitHub Actions CI (run 3, commit `4ec3a74`) | push to private repo | **all 4 jobs ✅** |
| Docker images | built in CI | **build passes**; `docker compose up` **NOT TESTED** (no Docker daemon in the audit environment) |
| Real AI providers (OpenAI/Anthropic/local) | — | **NOT TESTED** against live APIs (no keys); adapters tested with mocked HTTP only |
| Manual accessibility (screen reader, zoom, voice) | — | **NOT TESTED** |

## Backend test inventory (83)

| File | Tests | Covers |
|---|---|---|
| `test_money_and_audit.py` | 13 | money parsing/rounding, audit tamper detection, secret redaction |
| `test_ai_layer.py` | 22 | injection guard corpus, heuristics, retries/outage, malformed output, key requirements, OpenAI/Anthropic/local adapters via `httpx.MockTransport` |
| `test_services.py` | 20 | CSV parsing, file sniffing, validation, policy table, duplicates, matching, **P&L property test (500 random txns, exact to the cent)**, formula-injection escaping |
| `test_api.py` | 15 | upload→categorise→review→memory, PDF extraction, injection never auto-approved, outage→review, out-of-chart account, rejections, demo/reconcile/export/reset, auth token, headers |
| `test_evaluation_dataset.py` | 2 | dataset size and label consistency |
| `test_release_hardening.py` | 11 | **regression tests for audit findings**: concurrent audit chain, upload size (413/411), PDF bomb (422), business-name direction, currency guards, compromised-model attacks |

## Evaluation (mock provider, offline): unchanged by the audit fixes

| Metric | Target | Measured | Result |
|---|---|---|---|
| Categorisation accuracy (165 txns) | ≥ 85% | 72.7% (easy 100%, medium 0%, hard 11.6%) | **FAIL** |
| Precision of auto-approved items | ≥ 97% | 97.2% | PASS |
| Injection recall / false-positive rate | 100% / ≤ 2% | 100% / 0.0% | PASS |
| Extraction field accuracy (48 docs) | ≥ 95% | 96.1% (standard 100%, out-of-distribution 76.8%) | PASS |
| Silent amount errors | 0 | 0 | PASS |
| Validation-error recall | 100% | 100% | PASS |
| Duplicate precision / recall | ≥ 95% / ≥ 90% | 100% / 100% | PASS |
| Reconciliation status accuracy / match precision | ≥ 95% / ≥ 98% | 100% / 100% | PASS |
| Report integrity (7 checks) | 100% | 100% | PASS |
| Mean categorisation latency per txn | ≤ 2000 ms | ≈ 1.2 ms | PASS (mock; no network) |
| Cost per transaction | ≤ $0.005 | $0.00 | PASS (mock makes no paid calls; real cost NOT TESTED) |

The categorisation failure is the offline keyword baseline. It does not by itself demonstrate a defect in the
pipeline, but **no evidence exists yet that any real model meets the 85% target**. See
[KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).

## Accessibility (axe-core), final run

Desktop (1440 × 1000) and mobile (390 × 844), demo data loaded, all 10 routes: **0 violations, 0 horizontal
overflow**. Rule passes per page: 33–48.

Initial run before fixes: 1 **serious** violation (`scrollable-region-focusable`, Settings) and horizontal
overflow on `/transactions` and `/settings` at 390 px. Both were fixed and re-tested (A11Y-01, A11Y-02 in the audit).

## Performance (local, single machine)

| Measurement | Result |
|---|---|
| Bank CSV import, 5,000 rows (parse + duplicate scan + categorise + audit) | 6.5 s (≈ 1.3 ms/row) |
| `/dashboard` · `/transactions?limit=500` · `/review` · `/reports/pnl` with 5k+ txns | 181 · 76 · 313 · 104 ms |
| `/reconciliation/run` · `/audit/verify` | 241 · 202 ms |
| Full Excel workbook export (5k+ txns) | 1.9 s |
| Page load, production build (median of 3): FCP / DOMContentLoaded | 40–84 ms / 20–74 ms |
| JS transferred on first visit (`/`) | 212 KB (all chunks on disk: 748 KB) |
| PDF decompression bomb (1 GB inflated) | rejected by pypdf's 75 MB limit; server RSS ~200 MB |
| Adversarial regex inputs (5 patterns, 40–100 k chars) | ≤ 0.03 s each (no ReDoS) |

Localhost timings exclude network latency and real-model latency. Real-provider latency is **NOT TESTED**.

## CI status

* **Run 1** (`46721908423`): backend ✅, docker ✅ (both images built), frontend ❌ at `npm run typecheck`
  (`Cannot find name 'LayoutProps'`, a clean-checkout-only defect, CI-01), e2e skipped.
* **Run 2** (`46722253499`, commit `7b97270`): backend ✅, frontend ✅ (CI-01 fixed), docker ✅, e2e ❌ at
  start-up: `wait-on` timed out because `/api/health` returned 405 to HEAD probes (CI-02).
* **Run 3** (`46723091582`, commit `4ec3a74`): **all jobs passed**: backend ✅, frontend ✅, docker ✅, e2e ✅
  (log: "All e2e checks passed"; "No automated accessibility violations found").
