# PermitSignal production-readiness record

Last reviewed: 2026-12-12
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
- The generic Humboldt manifest pilot was attempted on 2026-12-12 with a three-page per-source cap. All four initial URL requests timed out from the connected Mac; zero documents were processed and the run exited non-zero. This is an observed reachability failure from that network, not evidence that the official websites are down. The dedicated Accela connector has separate prior bounded validation recorded in `docs/ACCELA_HUMAN_REVIEW.md`; rerun its manual probe and integration workflows after this merge to reconfirm current availability.
- Docker CLI is installed, but the local Docker daemon was not running; the image build and container smoke test could not be completed. Docker Compose configuration validation passed.
- A production-mode local Uvicorn smoke test passed: public health, missing-key rejection, valid-key access, root UI, CSV export, security headers, no wildcard CORS, and startup refusal without a production API key.
- A version 0.3.0 Python wheel built successfully and includes the static dashboard asset; runtime resolution supports source checkouts, installed wheel data, and an explicit container path.
- The production-mode Uvicorn smoke test passed after the Accela and CSV integration: health, dashboard delivery, missing/valid API-key behavior, CSV attachment response, security headers, and no wildcard CORS. Production startup without an API key correctly fails.
- Document content hashes now include both title and extracted text. An existing database from version 0.2.x will treat previously stored documents as changed and reprocess them once.
- A production host still needs TLS ingress, a persistent data volume, secret injection, backups, and network-level outbound egress restrictions. Application DNS checks alone cannot fully prevent DNS rebinding.
- GitHub Actions on the pushed release commit passed on Python 3.11 and 3.12. The live Accela probe passed; the bounded seven-day integration retrieved 29 Building and 7 Planning/Administrative records with complete portal counts; the sanitized 25-record review sample was generated and uploaded successfully.
- No Render PermitSignal service or managed database currently exists in the connected workspace. No production deployment has been created. No public deployment should be considered production-ready until source reachability, the container build, and those host controls are configured and verified.

## Operational release gates

1. Generate and store `PERMITSIGNAL_API_KEY` in the hosting provider's secret manager; never commit it.
2. Set `PERMITSIGNAL_ENV=production` and a persistent `PERMITSIGNAL_DATABASE_PATH`.
3. Restrict crawler egress to approved public destinations; block loopback, private, link-local, metadata, and control-plane ranges at the network layer.
4. Terminate TLS at managed ingress and expose only the HTTPS endpoint.
5. Configure encrypted database backups and test restore.
6. Run the Humboldt pilot, review source failures and the first 25 opportunities, and confirm evidence quality with local users before activating additional county manifests.
