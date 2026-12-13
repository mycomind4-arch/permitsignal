# PermitSignal production-readiness record

Last reviewed: 2026-12-13
Canonical repository: `mycomind4-arch/permitsignal`

## Pass 1 — Repository and architecture audit

- Canonical implementation: Python 3.11+, FastAPI, HTTPX, BeautifulSoup, pypdf, SQLite, Docker.
- Browser operations UI is served by the API from `static/index.html`.
- Ingestion is deterministic and evidence-linked; OCR is intentionally not enabled by default.
- Source manifests: Humboldt, Mendocino, Sonoma, and San Luis Obispo counties. Humboldt is the bounded pilot; SLO sources remain inactive pending review.
- No production deployment or persistent production database was configured at the start of this pass.
- The repository also contained an unmerged Humboldt-specific Accela connector, product vision, open-source reuse audit, bounded portal probe, and human-review workflow. Those existing changes have now been integrated rather than replaced.
- All four checked-in county manifests parse and validate; every source URL is HTTPS and source IDs are unique. The `reviewed_on` dates remain 2026-07-16 and are now stale pending live revalidation.
- The service is a container workload, not a Cloudflare Pages-only application.

## Pass 2 — Production hardening implemented

- Production startup requires a random API key of at least 32 characters.
- CORS is disabled by default; optional cross-origin access requires an explicit allow-list, and production rejects wildcard or non-HTTPS origins.
- Added browser security headers and no-store API responses.
- API keys are held in session storage rather than persistent local storage.
- The Accela connector is restricted to Humboldt's official HTTPS portal and agency path, follows bounded public Building/Planning searches, checks pagination completeness, and preserves source record identifiers/status/evidence.
- The manual human-review sample withholds free-text project titles and descriptions, excludes structured address/parcel fields, and publishes only record metadata, trade matches, and public evidence links. The earlier sample artifact containing individual names was deleted; the replacement artifact was checked for those names and contact/address patterns.
- The public-repository pilot evidence workflow now publishes aggregate counts only; raw ingestion logs and record-level JSON/CSV are not uploaded.
- Escaped source-derived UI values, removed JSON-in-inline-event-handler rendering, and restricted evidence links to HTTP(S).
- CSV exports neutralize spreadsheet formula prefixes and download with an attachment header.
- Download bodies are streamed and bounded before full buffering; content length is checked early.
- Redirects are limited to the manifest's configured hosts and HTTPS cannot downgrade to HTTP.
- Per-source page limits cannot be overridden by a larger request limit.
- Public API errors no longer include raw exception details; stored run errors expose only host and exception class.
- Dependency audit identified outdated vulnerable pins in pypdf, Starlette/FastAPI, pytest, and setuptools; these were upgraded and the clean `pip-audit --skip-editable` check is now part of CI.
- SQLite connections enable foreign-key enforcement and a bounded busy timeout.
- Docker Compose binds the API to loopback by default.

## Pass 3 — Release verification

- Python 3.11 isolated environment created in `.venv` (ignored by Git).
- 71 unit and regression tests pass locally on Python 3.11, including Accela navigation, record parsing, privacy redaction, CSV formula safety, CORS validation, and static-asset resolution.
- A production-mode API smoke test verifies public health, protected endpoints, valid/invalid API-key behavior, UI delivery, CSV export, and response security headers.
- Ruff lint, Python compile, JavaScript syntax, package wheel build, dependency audit, and local Uvicorn production smoke tests pass.
- Docker build and local container smoke tests remain required before release; they were blocked because the Docker daemon was not running.
- The generic Humboldt manifest pilot was attempted on 2026-12-12 with a three-page per-source cap. All four initial URL requests timed out from the connected Mac; zero documents were processed and the run exited non-zero. This is an observed reachability failure from that network, not evidence that the official websites are down. The dedicated Accela connector is a separate integration and was successfully revalidated from GitHub Actions on 2026-12-13.
- Docker CLI is installed, but the local Docker daemon was not running; the image build and container smoke test could not be completed. Docker Compose configuration validation passed.
- A production-mode local Uvicorn smoke test passed: public health, missing-key rejection, valid-key access, root UI, CSV export, security headers, no wildcard CORS, and startup refusal without a production API key.
- A version 0.3.0 Python wheel built successfully and includes the static dashboard asset; runtime resolution supports source checkouts, installed wheel data, and an explicit container path.
- The production-mode Uvicorn smoke test passed after the Accela and CSV integration: health, dashboard delivery, missing/valid API-key behavior, CSV attachment response, security headers, and no wildcard CORS. Production startup without an API key correctly fails.
- Document content hashes now include both title and extracted text. An existing database from version 0.2.x will treat previously stored documents as changed and reprocess them once.
- A production host still needs TLS ingress, a persistent data volume, secret injection, backups, and network-level outbound egress restrictions. Application DNS checks alone cannot fully prevent DNS rebinding.
- GitHub Actions on the pushed release commit passed on Python 3.11 and 3.12. The live Accela probe passed; the bounded seven-day integration retrieved 29 Building and 7 Planning/Administrative records (36 total) with complete portal counts.
- The sanitized 25-record review sample contains 18 Building and 7 Planning records. Eleven of the 25 have at least one heuristic trade match (six electrical, three roofing, two HVAC, one concrete, one excavation; records can match multiple trades); 14 have no trade match. This is an initial coverage observation, not a precision/recall result. A human still needs to review source evidence before these are treated as sales-qualified leads.
- The replacement review artifact was checked for the names found in the earlier version, email/phone patterns, parcel identifiers, and a sample address; the earlier artifact was deleted. The public-repository pilot workflow was also changed to publish aggregate counts only.
- No Render PermitSignal service or managed database currently exists in the connected workspace; the only existing web service is unrelated. No production deployment has been created. No public deployment should be considered production-ready until the container build, a persistent database volume, secret injection, TLS, backups, and network-level egress controls are configured and verified.

## Operational release gates

1. Generate and store `PERMITSIGNAL_API_KEY` in the hosting provider's secret manager; never commit it.
2. Set `PERMITSIGNAL_ENV=production` and a persistent `PERMITSIGNAL_DATABASE_PATH`.
3. Restrict crawler egress to approved public destinations; block loopback, private, link-local, metadata, and control-plane ranges at the network layer.
4. Terminate TLS at managed ingress and expose only the HTTPS endpoint.
5. Configure encrypted database backups and test restore.
6. Run the Humboldt pilot, review source failures and the first 25 opportunities, and confirm evidence quality with local users before activating additional county manifests.


## Dashboard-triggered Humboldt Accela integration — 2026-12-13

- Added an authenticated POST /v1/accela/run route that reuses the existing Humboldt connector and normalization pipeline.
- The route accepts only the fixed building, planning, or both module choices; it does not accept arbitrary URLs or source hosts.
- Date ranges are validated and capped at 366 days. The page limit is capped at 10 pages per module, and the shared ingestion lock prevents overlapping runs.
- Each module run is recorded in run history; saved opportunities retain the existing evidence links and source facts. Responses expose counts and completeness, not record-level personal data.
- The dashboard now includes a Humboldt Accela panel with module, date-range, and page-limit controls, plus completion/partial status and a link to saved opportunities.
- Local verification after this change: Ruff passed; 75 tests passed; Python compilation and inline JavaScript syntax checks passed. The dashboard-triggered live route has not yet been exercised against the production portal from a hosted deployment.
- The dashboard action is protected by the same API-key dependency as other /v1 endpoints. Production hosting remains a separate release gate; no production service has been deployed.

## Local dashboard/API end-to-end verification — 2026-12-13

- Started the API and dashboard locally against a fresh temporary SQLite database at `/tmp/permitsignal-e2e.db`; no existing user database or production service was used.
- Verified `/health` returns HTTP 200 and the dashboard root serves HTTP 200 with the Humboldt Accela control present.
- Verified an unauthenticated `POST /v1/accela/run` is rejected with HTTP 401.
- Executed the authenticated dashboard API route against the official Humboldt Accela public portal for 2026-12-06 through 2026-12-13, with a five-page cap per module.
- Live result: Building 29/29 across 3 pages; Planning and Administrative Permits 7/7 across 1 page; 36 total records saved; both module searches reported complete.
- Verified the saved 36 opportunities, two source definitions, two completed run-history entries, and aggregate dashboard statistics through the authenticated read APIs.
- This is a successful local end-to-end API/data-path test, not a browser-automation test of clicking the control and not a hosted production deployment. A user-facing browser session must still enter its API key in the dashboard prompt.


## Hosting decision — $0/month ceiling — 2026-12-13

- User selected a $0/month hosting ceiling and SQLite with persistent storage. No paid resources or production cloud service are authorized.
- Render's free web service does not provide persistent filesystem storage; persistent disks require a paid service. Therefore Render free tier is not a valid production host for this SQLite design.
- Added `docker-compose.production.yml` for a production-mode local container with a required 32+ character API key, loopback-only binding, and a named Docker volume mounted at `/data`. The existing Dockerfile writes SQLite to `/data/permitsignal.db`.
- Added `docs/ZERO_COST_LOCAL_DEPLOYMENT.md` with startup, persistence, backup, and hosting-boundary instructions. This costs $0 in additional hosting fees when run on existing user-owned hardware, but it is not public always-on hosting.
- No Render service, disk, database, blueprint, or other paid resource was created. Any future public hosting proposal must show the complete current monthly cost and obtain explicit approval before resource creation.
