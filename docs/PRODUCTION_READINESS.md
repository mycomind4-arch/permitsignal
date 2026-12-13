# PermitSignal production-readiness record

Last reviewed: 2026-12-12
Canonical repository: `mycomind4-arch/permitsignal`

## Pass 1 — Repository and architecture audit

- Canonical implementation: Python 3.11+, FastAPI, HTTPX, BeautifulSoup, pypdf, SQLite, Docker.
- Browser operations UI is served by the API from `static/index.html`.
- Ingestion is deterministic and evidence-linked; OCR is intentionally not enabled by default.
- Source manifests: Humboldt, Mendocino, Sonoma, and San Luis Obispo counties. Humboldt is the bounded pilot; SLO sources remain inactive pending review.
- No production deployment or persistent production database was configured at the start of this pass.
- All four checked-in county manifests parse and validate; every source URL is HTTPS and source IDs are unique. The `reviewed_on` dates remain 2026-07-16 and are now stale pending live revalidation.
- The service is a container workload, not a Cloudflare Pages-only application.

## Pass 2 — Production hardening implemented

- Production startup requires a random API key of at least 32 characters.
- Removed wildcard CORS; the browser UI and API are same-origin.
- Added browser security headers and no-store API responses.
- API keys are held in session storage rather than persistent local storage.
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
- 33 unit and regression tests pass locally on Python 3.11.
- A production-mode API smoke test verifies public health, protected endpoints, valid/invalid API-key behavior, UI delivery, CSV export, and response security headers.
- Ruff lint, Python compile, JavaScript syntax, package wheel build, dependency audit, and local Uvicorn production smoke tests pass.
- Docker build and local container smoke tests remain required before release; they were blocked because the Docker daemon was not running.
- The bounded Humboldt live pilot was attempted on 2026-12-12 with a three-page per-source cap. All four initial URL requests timed out; zero documents were processed and the run exited non-zero. This is an observed reachability failure from the connected Mac, not evidence that the official websites are down. Source availability and extraction quality remain unverified.
- Docker CLI is installed, but the local Docker daemon was not running; the image build and container smoke test could not be completed.
- A production-mode local Uvicorn smoke test passed: public health, missing-key rejection, valid-key access, root UI, CSV export, security headers, no wildcard CORS, and startup refusal without a production API key.
- A version 0.3.0 Python wheel built successfully and includes the static dashboard asset; runtime resolution supports source checkouts, installed wheel data, and an explicit container path.
- Document content hashes now include both title and extracted text. An existing database from version 0.2.x will treat previously stored documents as changed and reprocess them once.
- A production host still needs TLS ingress, a persistent data volume, secret injection, backups, and network-level outbound egress restrictions. Application DNS checks alone cannot fully prevent DNS rebinding.
- No public deployment should be considered production-ready until source reachability, the container build, and those host controls are configured and verified.

## Operational release gates

1. Generate and store `PERMITSIGNAL_API_KEY` in the hosting provider's secret manager; never commit it.
2. Set `PERMITSIGNAL_ENV=production` and a persistent `PERMITSIGNAL_DATABASE_PATH`.
3. Restrict crawler egress to approved public destinations; block loopback, private, link-local, metadata, and control-plane ranges at the network layer.
4. Terminate TLS at managed ingress and expose only the HTTPS endpoint.
5. Configure encrypted database backups and test restore.
6. Run the Humboldt pilot, review source failures and the first 25 opportunities, and confirm evidence quality with local users before activating additional county manifests.
