# Contributing to LedgerPilot AI

Thanks for helping! Bug reports, evaluation results from real providers, documentation and code are all welcome.

## Ground rules

1. **AI never computes authoritative numbers.** New features must keep the split described in
   [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): the model interprets, deterministic code calculates and decides.
2. **Money is integer cents.** Use `app.money` helpers; never use floats for amounts.
3. **Every AI suggestion and human decision is audited** via `app.services.audit.log_event`.
4. **Uncertain means review.** New failure modes must route items to the review queue, not drop them silently.
5. **No real financial or personal data** in issues, tests, fixtures or screenshots. Use synthetic data.
6. **Report measured results only.** Don't claim performance you haven't measured. Evaluation contributions must
   include the provider, model, date and the generated `results/*.md`.

## Development setup

```bash
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt
```

```bash
cd frontend && npm install
```

## Before opening a pull request

```bash
cd backend && ruff check . && pytest && python -m evaluation.run_eval
```

```bash
cd frontend && npm run typecheck && npm run lint && npm test && npm run build
```

With both servers running, also run `node scripts/e2e-smoke.mjs` (needs Playwright and Chromium).

* Add tests for new behaviour. Backend changes to financial logic need a test that pins the exact cents.
* UI changes must stay keyboard-accessible: labelled controls, visible focus, sufficient contrast, and meaning
  conveyed by more than colour alone. Include a screenshot of UI changes.
* Keep pull requests focused, and describe what you tested.
* If you change the evaluation dataset, regenerate it with `python -m evaluation.generate_dataset`, rerun the
  evaluation, and commit the updated results, including any metric that got worse.

## Adding an AI provider

Implement `complete(request, timeout) -> ProviderResponse` (see `app/ai/providers/base.py`), wire it into
`build_provider`, and add tests with `httpx.MockTransport`. No test may make a real network call.

## Code of conduct

Be respectful and constructive. Harassment or discrimination is not tolerated. Maintainers may remove content or
contributors that violate this.

By contributing, you agree that your contributions are licensed under the MIT License.
