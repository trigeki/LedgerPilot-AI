# Security policy

## Reporting a vulnerability

Please **do not open a public issue** for security problems. Use GitHub's
[private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)
on this repository ("Security" tab → "Report a vulnerability"). Include steps to reproduce and the impact. We aim
to acknowledge reports within 7 days. This is a volunteer project and there is no bug bounty.

Never include real financial records, API keys or personal data in a report. Use the synthetic demo data.

## Supported versions

Only the latest release on `main` receives fixes.

## Threat model and implemented controls

LedgerPilot processes sensitive financial documents and sends text to third-party AI providers when one is
configured. Controls in v0.1:

| Area | Control |
|---|---|
| Secrets | API keys are read only from environment variables (`SecretStr`), sent only in provider request headers, and never logged, returned by the API or written to the audit log. Payload keys named like secrets are redacted. `.env` is git-ignored. |
| Prompt injection | Heuristic detection forces human review; unguessable per-request data boundaries; control tokens stripped; the model has no tools or data access; output is schema-validated against an account allowlist; extracted amounts are verified against the source. |
| Uploads | Size limit (`MAX_UPLOAD_MB`); type detected by magic bytes; only PDF/PNG/JPEG/WEBP/CSV/TXT accepted; encrypted and oversized PDFs rejected; random storage names; filenames sanitised; files are never served back or executed. |
| Exports | CSV/XLSX formula injection prevented by escaping cells that start with `= + - @`. |
| Access | Optional sign-in gate (`APP_USERNAME`/`APP_PASSWORD`, HTTP Basic, constant-time comparison) in the Next.js proxy; the API token is injected server-side and client-supplied `Authorization` headers are discarded. |
| API | Optional bearer token (`API_TOKEN`, constant-time comparison); upload `Content-Length` checked before the body is buffered; CORS allowlist; Pydantic input validation; generic 500 responses without stack traces; OpenAPI docs disabled when `APP_ENV=production`. |
| Browser | CSP (`default-src 'self'`, `frame-ancestors 'none'`), `X-Content-Type-Options`, `Referrer-Policy: no-referrer`, `Permissions-Policy`; no third-party scripts, fonts, cookies or analytics. |
| Integrity | Hash-chained audit log with a verification endpoint; SQLite transactions take the write lock up front (`BEGIN IMMEDIATE`), so concurrent requests cannot fork the chain; integer-cent arithmetic. |
| Containers | Non-root users; the backend is not published to the host in Docker Compose; the frontend binds to 127.0.0.1. |
| Errors | Provider errors are reported by status code only; response bodies, which may contain document content, are not echoed. |

## Known limitations (read before deploying beyond your own machine)

* **Single shared login, no roles.** Set `APP_USERNAME`/`APP_PASSWORD` to require HTTP Basic sign-in on every page
  and API call, and `API_TOKEN` so the backend only accepts calls the frontend forwards. Basic auth has no logout,
  lockout or MFA, and sends credentials on every request, so **HTTPS is mandatory** (terminate TLS at a reverse
  proxy). Multi-user accounts with roles are on the roadmap. For anything beyond a trusted small team, put an
  identity-aware proxy (OAuth2 Proxy, Cloudflare Access, etc.) in front.
* **The audit log is tamper-evident, not tamper-proof.** Someone with write access to the database can rewrite the
  whole chain. For stronger guarantees, ship events to write-once storage.
* **Data at rest is not encrypted** by the application. Use full-disk or volume encryption.
* **No rate limiting.** Add it at the reverse proxy.
* **Injection detection is heuristic.** It can be evaded. The deterministic checks and human review are the backstop.
* `script-src 'unsafe-inline'` is required by the current Next.js setup. A nonce-based CSP is on the roadmap.
* Sending documents to a cloud AI provider transfers that data to the provider. Review their data-retention
  terms, or use `local`/`mock`.
