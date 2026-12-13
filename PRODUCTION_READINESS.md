> Historical baseline review from 2026-12-08. The current production pass and verified release gates are maintained in [docs/PRODUCTION_READINESS.md](docs/PRODUCTION_READINESS.md).

# PermitSignal production-readiness review

**Review date:** 2026-12-08  
**Branch:** `hardening/production-readiness-2026-12-08`  
**Release decision:** **Not approved for public production launch.** This pass hardens several application-level defaults, but infrastructure and operational gates remain.

## Changes in this branch

- CORS is disabled by default. Cross-origin browser access requires explicit origins in `PERMITSIGNAL_CORS_ORIGINS`.
- Production rejects wildcard CORS and non-HTTPS CORS origins.
- Added baseline response headers: content-type sniffing protection, referrer policy, frame denial, permissions policy, and production HSTS.
- Unexpected ingestion failures are logged server-side and return a generic API error instead of exposing exception text to callers.
- CSV exports neutralize spreadsheet formula prefixes and use an attachment filename.
- Dashboard rendering escapes public-source-derived text and validates external evidence links before rendering them.
- Added tests for CORS validation and CSV formula neutralization.

## Required before public production

| Area | Status | Required action |
|---|---|---|
| Authentication | Blocked | Replace the single shared API key with user/org authentication and authorization before offering this to multiple customers. |
| Browser credential storage | Review required | The current UI stores its API key in browser local storage. Revisit credential/session design before a multi-user public release. |
| SSRF / outbound network | Blocked | Enforce deployment-level outbound egress controls. DNS checks in application code alone do not fully prevent DNS rebinding or resolution races. |
| Source reliability | Blocked | Re-run each enabled official source, record access/failure evidence, and review the first 25 extracted records manually. |
| Extraction quality | Blocked | Validate classification, dates, project values, trade tags, duplicate handling, and confidence against a labeled sample. Confidence is a heuristic, not a calibrated probability. |
| Rate limiting / abuse | Blocked | Add request and ingestion rate limits, concurrency controls, and maximum run duration at the service or gateway layer. |
| Data protection | Blocked | Define retention, backup frequency, restore testing, and data deletion procedures. |
| Observability | Blocked | Add structured run metrics, alerting for failed/empty crawls, and operational log retention. |
| Frontend security | Improved; verify | Dynamic source-derived text is escaped and external links are protocol-checked. Complete a browser-level XSS regression pass before public release. |
| Deployment | Not verified | No production service or public deployment is certified by this review. |

## Local smoke test

Requires Docker Desktop with Compose:

```bash
cp .env.example .env
docker compose up --build
```

Open `http://localhost:8000` and verify:

1. Dashboard loads and health returns `/health`.
2. API docs load at `/docs`.
3. Empty database displays a truthful empty state.
4. Run one reviewed source manifest only after confirming the target public source is appropriate to crawl.
5. Inspect the run record, source evidence URLs, extracted fields, and errors.
6. Export CSV and confirm values beginning with spreadsheet formula characters are treated as text.

Stop with `Ctrl+C`; use `docker compose down` to stop containers. The named volume is retained unless explicitly removed.

## Scope and caveats

This review did not merge to `main`, deploy to production, trigger a live crawl, or certify legal/commercial accuracy. CI passing is necessary but not sufficient. The product should remain a controlled local pilot until the blocked release gates above are addressed and the source sample is manually validated.
