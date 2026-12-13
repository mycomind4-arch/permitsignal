# PermitSignal

PermitSignal converts fragmented municipal pages and public documents into structured,
evidence-linked commercial opportunities for contractors, suppliers, distributors, design
firms, and local sales teams.

This repository contains a real ingestion and monitoring foundation. It does not ship mock
opportunities. The included Humboldt County manifest points only to official public sources.

## Product direction

**PermitSignal sees opportunity before it becomes obvious — from first proposal to finished project.**

The initial customer is a contractor seeking relevant work earlier and with less research effort. The initial pilot market is Humboldt County, California, with a measured path to broader California coverage. The long-term vision is a construction-development intelligence platform for contractors, suppliers, developers, investors, design firms, and other businesses.

Read [docs/PRODUCT_VISION.md](docs/PRODUCT_VISION.md) before planning features or changing product scope. It is the strategic source of truth for the product promise, customer and market focus, capabilities, roadmap, integrity rules, and development guardrails. Proposed roadmap features must not be described as implemented until verified.

## What works

- Safe crawling of authorized public HTTP and HTTPS hosts, including redirect validation
- HTML and ordinary text-PDF extraction, with optional Docling support
- Content hashing and change detection so unchanged documents are not reprocessed
- Deterministic permit, bid, planning, zoning, development, license, filing, and transfer signals
- Structured extraction for project value, units, square footage, address, deadline, phase,
  applicant, developer, architect, contractor, and relevant trades when present in source text
- Evidence URL, excerpt, document hash, matched terms, and a heuristic confidence score on every opportunity
- SQLite persistence for sources, documents, opportunities, change events, and monitored runs
- API-key protection in production, CSV export, run history, source inventory, and statistics
- A repeatable CLI suitable for cron or a managed scheduler
- A Humboldt-specific Accela connector for public Building and Planning records, including WebForms navigation, date-window search, header-based parsing, pagination, and completeness reporting
- Docker deployment and tests covering extraction, source security, hashing, and change detection

PaddleOCR is recorded as an optional engine but is deliberately not invoked until confidence and
human-review gates for scanned pages are implemented. The displayed confidence score is a
rule-based relevance heuristic, not a calibrated probability or a guarantee that a lead is valid.

## Quick start

Requirements: Docker and Docker Compose.

```bash
cp .env.example .env
docker compose up --build
```

Open `http://localhost:8000`. API documentation is available at `/docs`. In production, set
`PERMITSIGNAL_ENV=production` and a randomly generated `PERMITSIGNAL_API_KEY` of at least 32
characters; protected requests use the `X-API-Key` header. The Compose port binds to loopback by
default; put a TLS-terminating reverse proxy or managed ingress in front of any public deployment.

### Production network boundary

The crawler rejects non-public resolved IP addresses, validates every redirect, restricts redirects
to the configured source hosts, and enforces a streaming response-size limit. DNS validation in an
application process cannot fully prevent DNS rebinding between validation and connection. A public
production deployment MUST also enforce outbound egress rules at the host, container, or network
layer so crawler traffic can reach only approved public destinations and cannot reach private,
loopback, link-local, metadata, or control-plane networks. Do not expose the API directly without
TLS, a strong API key, and that egress boundary.

Run the Humboldt source manifest once after verifying that its source URLs are still current:

```bash
docker compose run --rm api permitsignal run-sources \
  --manifest sources/humboldt-county.json
```

Inspect results:

```bash
curl http://localhost:8000/v1/opportunities
curl http://localhost:8000/v1/opportunities.csv
curl http://localhost:8000/v1/runs
```

## Humboldt Accela connector

The public Accela connector searches the Humboldt County Building and Planning and
Administrative Permits modules. It uses anonymous public search only; it does not access
account-only documents or submit payment or application actions.

Run both modules for the most recent seven days:

```bash
permitsignal run-accela --module both
```

Or use Docker:

```bash
docker compose run --rm api permitsignal run-accela --module both
```

Options:

- `--module building|planning|both` (default: `both`)
- `--start-date YYYY-MM-DD` and `--end-date YYYY-MM-DD` (default: last seven days)
- `--max-pages N` (default: 10)

The connector stores each normalized record as an evidence-linked opportunity and preserves
the external record ID, raw portal status, record type, source system, filed date, expiration
date, and parcel number when the public grid exposes it. It uses the record's public detail
URL as evidence. It does not infer a project phase from the raw portal status.

Each run prints counts and a completeness flag. If the portal caps its total (for example,
`100+`) or the configured page limit is reached before all rows are collected, the run is
marked incomplete rather than silently claiming full coverage. Narrow the date window and
rerun when a capped result needs reconciliation.

The connector is manually invoked; no recurring scrape schedule is enabled. The current browser UI does not yet trigger this Accela-specific connector directly; use the CLI or the manual GitHub Actions workflow. Review the sanitized 25-record sample before treating its heuristic trade matches as qualified leads.

## API surface

- `GET /health`
- `POST /v1/sources`
- `GET /v1/sources`
- `POST /v1/ingest`
- `GET /v1/opportunities`
- `GET /v1/opportunities.csv`
- `GET /v1/runs`
- `GET /v1/stats`

## Trust boundary

PermitSignal reports what appeared in a supplied public source. It does not guarantee that a
source is complete, current, or legally authoritative. Extracted entities are traceable to source
text and should be verified before consequential outreach. Deployments should also enforce an
egress allowlist because application-level DNS checks alone cannot eliminate every DNS-rebinding
risk.

## First revenue gate

Do not expand nationally yet. Run the Humboldt sources, review the first 25 results, and recruit
three local users in one high-value segment. The product earns the next build only after users
confirm that the alerts are earlier or easier to act on than their current process.

## Local development

Docker and Docker Compose are required for the documented container workflow:

```bash
cp .env.example .env
docker compose up --build
```

Then open `http://localhost:8000`. API documentation is at `/docs`; health is at `/health`.
The database is stored in the named `permitsignal_data` Docker volume.

## Production configuration

- Set `PERMITSIGNAL_ENV=production` and provide a unique, high-entropy `PERMITSIGNAL_API_KEY`.
- Leave `PERMITSIGNAL_CORS_ORIGINS` empty when the browser UI is served by this API. If a separate UI is used, list only its exact HTTPS origin(s), comma-separated.
- Do not expose the ingestion API directly to arbitrary internet clients. The current API-key model is a single shared credential, not per-user or per-organization authentication.
- Enforce outbound network egress restrictions at the deployment/network layer. Application DNS validation is defense in depth and does not fully eliminate DNS-rebinding or time-of-check/time-of-use risks.
- Configure durable database backups, restore testing, monitoring, rate limits, and an operational retention policy before handling customer data.

For the current $0/month configuration, use the production-hardened local Compose file:

```bash
cp .env.example .env
# Set a unique PERMITSIGNAL_API_KEY in .env (32+ characters).
docker compose -f docker-compose.production.yml up -d --build
```

This stores SQLite in a persistent Docker volume on your own machine and binds the API to loopback only. It is not a public hosted service. See [ZERO_COST_LOCAL_DEPLOYMENT.md](docs/ZERO_COST_LOCAL_DEPLOYMENT.md) for backup and operating instructions. A hosted persistent disk is not included in the $0 plan.

See [PRODUCTION_READINESS.md](PRODUCTION_READINESS.md) for the current release gate and known limitations.
