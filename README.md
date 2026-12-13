# PermitSignal

PermitSignal converts fragmented municipal pages and public documents into structured,
evidence-linked commercial opportunities for contractors, suppliers, distributors, design
firms, and local sales teams.

This repository contains a real ingestion and monitoring foundation. It does not ship mock
opportunities. The included Humboldt County manifest points only to official public sources.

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

