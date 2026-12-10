# Open-Source Reuse and Integration Audit

**Review date:** 2026-12-10  
**Target repository:** `mycomind4-arch/permitsignal`  
**Review branch:** `hardening/production-readiness-2026-12-08`  
**Pull request:** [#7 — Production readiness hardening](https://github.com/mycomind4-arch/permitsignal/pull/7)  
**Scope:** Read-only source review of PermitSignal and two public reuse candidates. No third-party code was copied. No live scrape or local test execution was performed as part of this audit.

## Executive decision

**Proceed with a small Humboldt-specific Accela adapter investigation. Do not transplant either external application wholesale.**

A key compatibility fact is now confirmed: Humboldt County uses Accela Citizen Access (ACA), and the county's official help page says public users can search and view permit information without an ACA account.

- Official county Accela support page: https://humboldtgov.org/2430/Accela-Support-Resources
- Official public portal: https://aca-prod.accela.com/HUMBOLDT/Welcome.aspx
- County ACA basic-search guide: https://humboldtgov.org/DocumentCenter/View/71649/Accela-Citizen-Access-ACA-Basic-Search-Quick-Reference

This makes `mzhc1/building-permit-scraper` directly relevant to the Humboldt pilot. Its Accela adapter is **not drop-in compatible** with PermitSignal, however. It uses synchronous `requests`, its own permit schema and pipeline, and an ASP.NET WebForms-specific workflow. The correct approach is to port selected parsing and completeness safeguards behind a PermitSignal-native adapter boundary.

The second candidate, `ramos333oz/Municipal-Permit-Scraper`, is a much larger Next.js/Supabase product with a separate data model, geocoding, routing, quote generation, and mapping. It is not a good code transplant for the current PermitSignal architecture.

## PermitSignal baseline reviewed

The review inspected the current `main` tree and the production-hardening branch, including:

- `sources/humboldt-county.json` and the Mendocino, Sonoma, and San Luis Obispo manifests
- `src/permitsignal/models.py`
- `src/permitsignal/engines.py`
- `src/permitsignal/extractor.py`
- `src/permitsignal/pipeline.py`
- `src/permitsignal/store.py`
- `src/permitsignal/api.py`
- `static/index.html`
- test and CI workflow files
- `PRODUCTION_READINESS.md` and `docs/PRODUCT_VISION.md`

### Existing capabilities worth preserving

PermitSignal already has a coherent, relatively small Python foundation:

- Configurable official-source manifests
- Async HTTP retrieval with redirect validation and download-size limits
- HTML and text-based PDF extraction, with optional Docling
- Content hashing and change detection
- Deterministic opportunity classification and field extraction
- Evidence URL, excerpt, document hash, matched terms, and heuristic confidence
- SQLite persistence for sources, documents, opportunities, changes, and runs
- API, CSV export, run history, source inventory, statistics, and a lightweight dashboard
- Docker workflow and CI tests

Do not replace this pipeline with the external projects' database, framework, or job orchestration. Extend it.

### Data-model gap for permit records

The existing `Opportunity` model is designed as a commercial signal, not a complete municipal permit record. It has useful fields such as project name, address, applicant, developer, contractor, project value, units, square footage, phase, trades, evidence URL, and excerpt. It does not currently provide dedicated fields for several Accela record attributes, including:

- External permit/application record ID
- Raw record status
- Record type
- Filing/opened date
- Parcel/APN identifier, when publicly exposed

Do not overload `phase` with a raw portal status or bury the permit number in a free-text summary. Before integrating Accela records, add optional, backward-compatible fields or a clearly defined structured source-record payload. Preserve the portal's raw status and record identifier as source facts; derive any normalized phase separately.

### Source-manifest scope note

The Humboldt manifest is active. The Mendocino and Sonoma manifests also contain active sources; San Luis Obispo is marked inactive. The product vision sets Humboldt as the initial validation market. Keep the operational pilot centered on Humboldt until the first source-quality and customer-validation gates are met. Do not infer that a manifest being present means its sources have been live-verified.

## Candidate 1: Accela building-permit scraper

Repository: https://github.com/mzhc1/building-permit-scraper  
Default branch reviewed: `master`  
License file: MIT (verified in the repository's `LICENSE`)  
Language: Python; requires Python 3.11+  
Main dependencies: `requests`, `beautifulsoup4`, `PyYAML`

### What is genuinely reusable

The most valuable parts are the platform-specific reliability techniques:

1. **Header-based column mapping.** Accela jurisdictions rename and reorder grid columns. The adapter maps visible header text to normalized fields instead of assuming fixed column positions.
2. **Real WebForms pagination.** It carries forward hidden state fields and follows the actual next-page postback rather than guessing page numbers.
3. **Completeness reconciliation.** It reads the grid's own “Showing X of Y” total and raises an error when collected rows do not reconcile. It handles the portal's capped “100+” display separately.
4. **Date-window slicing.** It uses small date windows to avoid portal result caps.
5. **Honest normalization.** Missing or ambiguous money, address, and residential fields remain null rather than being guessed.
6. **Regression fixtures.** Tests cover reordered columns, portal toolbar rows, pagination rows, alternate headers, address parsing, and under-collection.
7. **Operational politeness.** It uses a contact-bearing User-Agent, request delays, and a host-keyed limiter.

The upstream README reports 53 offline tests and a live Paso Robles run of 1,479 records. Those are upstream claims and committed sample artifacts; this audit did not rerun those tests or independently reproduce that scrape. There is also a documentation inconsistency: the Accela adapter module docstring still says it has not been run against a live jurisdiction, while the README describes a live Paso Robles run. Treat the README's evidence and sample output as useful, but verify behavior independently before relying on it.

### Why it is not a drop-in

- Its `BaseAdapter` and Accela implementation use synchronous `requests.Session`; PermitSignal's ingestion path is asynchronous and built around `httpx`.
- Its `Permit` schema is different from PermitSignal's `Opportunity` model.
- Its storage, CLI, DuckDB/dbt pipeline, and scheduling are separate from PermitSignal's SQLite/API pipeline.
- Its generic base fetch does not implement PermitSignal's URL/redirect security boundary. Do not transplant it unchanged.
- Its rate limiter uses local temporary files. The upstream explicitly documents that it is a single-machine politeness mechanism, not a distributed limiter or security boundary.
- The Accela adapter is specific to ACA's ASP.NET WebForms workflow. It does not make PermitSignal a universal portal scraper.

### Humboldt compatibility

The official Humboldt county material confirms ACA and public anonymous search. The current portal is under the `HUMBOLDT` agency path. The upstream scraper's default search path targets the Building module, which is a plausible starting point, but this audit did **not** confirm that its exact selectors, form control names, date filters, or result-grid headers match Humboldt's current deployment.

The first compatibility task is therefore a low-volume, read-only smoke/probe against the official Humboldt portal. Confirm the actual search page and module before writing a full adapter. Also determine whether Planning and Administrative Permits live in separate ACA modules and whether the public search interface exposes the fields needed for early opportunity discovery.

### Recommended integration design

- Add a PermitSignal-native portal adapter interface rather than importing the external application's full `BaseAdapter`.
- Use PermitSignal's existing async HTTP client/session approach, with host allowlisting and redirect validation preserved on every request.
- Implement an ACA-specific adapter for Humboldt using the proven header mapping, hidden WebForms state handling, real next-page postback handling, date-window slicing, and grid-total reconciliation concepts.
- Emit one normalized source record per permit/application with its record-detail URL and a compact source excerpt. Map it into PermitSignal's evidence-backed opportunity model without losing the raw record ID, status, type, or date.
- Add saved HTML fixtures from the public portal and deterministic offline tests before any scheduled live run.
- Keep request rates conservative and record source-level completeness, parse failures, rejected rows, and field fill rates.
- Do not fetch or expose account-only documents, private attachments, or other non-public material. Public search access is not a blanket authorization for aggressive crawling; respect applicable portal terms and reasonable request limits.

### Reuse decision

**Selected concepts: YES. Whole-project transplant: NO.**  
**Priority: High**, because the actual Humboldt portal is Accela and the candidate contains unusually relevant pagination/completeness tests.

## Candidate 2: Municipal Permit Scraper

Repository: https://github.com/ramos333oz/Municipal-Permit-Scraper  
Default branch reviewed: `main`  
Repository metadata and `LICENSE` file: MIT  
README license badge/text: ISC (mismatch; the checked-in LICENSE file says MIT)  
Last repository push shown by GitHub metadata: 2025-08-26

### Useful reference material

- Leaflet map composition and marker/filter interaction ideas
- Permit list and detail presentation patterns
- Bulk CSV import workflow concepts
- Geocoding and PostGIS data-shape examples

### Why it should not be transplanted

- It is a Next.js 15 / React / Supabase application, while PermitSignal currently uses a Python API and a small static dashboard.
- Its architecture assumes Supabase authentication, Postgres/PostGIS, its own permit schema, and multiple API routes.
- Its feature set includes Southern California grading-permit workflows, depots, drive-time calculations, and quote generation that do not belong in the first Humboldt intelligence release.
- The Leaflet map component contains placeholder Southern California depot coordinates and embeds permit-derived values into popup HTML strings. Do not reuse those popup templates as-is; unescaped dynamic HTML is an avoidable injection risk.
- Pulling the project in would add a large dependency and operational surface before PermitSignal has validated its first 25 local records.

### Reuse decision

**UX reference only; no code transplant recommended for the current milestone.** If PermitSignal later needs a map, implement a small, purpose-built map view using the existing normalized opportunity data and a separately reviewed mapping component.

## Other candidates from the initial scan

| Candidate | Decision | Reason |
|---|---|---|
| [GeoLibre](https://github.com/opengeos/GeoLibre) | Reference only | Mature geospatial stack, but far larger than the current need. Revisit only if advanced spatial analysis becomes a validated requirement. |
| [Permit-MCP](https://github.com/tracewalters/Permit-MCP) | Monitor | MIT-licensed MCP/CLI architecture is interesting, but its public description says real Accela, Tyler, and OpenGov adapters are planned; the end-to-end demo uses fixtures. Not a source-ingestion shortcut today. |
| [PermitStack Python SDK](https://github.com/PermitStack/permitstack-python) | Vendor/API evaluation only | It is a client for a paid data API, not a reusable scraper implementation. No reuse license was confirmed in this audit. Keep out of the low-cost pilot unless a cost/coverage comparison justifies it. |

## Priority integration plan

Keep this as one controlled capability, not a platform rewrite.

### Step 1 — Confirm Humboldt ACA behavior

- Use the official public portal and county's own basic-search instructions.
- Confirm the exact public search route, Building module parameters, available date filters, visible headers, record-detail URL pattern, and pagination controls.
- Make only a small, low-volume probe. Do not run a year-long scrape.

**Exit gate:** A successful public search page and a captured, sanitized result-grid fixture with no login or private account data.

### Step 2 — Build the adapter offline-first

- Implement a narrow ACA adapter behind a PermitSignal-native interface.
- Add fixtures for the Humboldt grid, empty results, alternate headers, pagination, and capped totals if present.
- Add tests that prove pagination completeness and reject malformed or unexpected portal responses.
- Preserve current outbound-host and redirect validation.

**Exit gate:** Deterministic tests pass; parser emits correctly mapped records with source URLs and raw status/record IDs.

### Step 3 — Connect to PermitSignal's evidence model

- Add backward-compatible permit-record fields.
- Preserve each record's source URL, source excerpt, retrieval timestamp, and content hash.
- Keep raw source facts distinct from inferred phase, trade matches, and confidence.
- Make duplicate behavior idempotent across repeated runs.

**Exit gate:** A fixture-backed ingestion run creates stable, evidence-linked records without breaking existing source ingestion or API responses.

### Step 4 — Validate the first live sample

- Run a bounded, reviewed sample.
- Compare counts against portal totals wherever the portal provides them.
- Manually inspect the first 25 records for accuracy, duplicate handling, missing fields, trade relevance, and useful timing.
- Record failures and field fill rates; do not silently report partial coverage as complete.

**Exit gate:** The first 25 records are manually reviewed and the source is reliable enough to support a small contractor feedback test.

## Explicit non-actions

This audit did not:

- Copy or vendor any third-party source code.
- Change the PermitSignal application, dependencies, schemas, or source manifests.
- Run a live Accela scrape.
- Independently rerun the upstream Accela scraper's test suite.
- Merge PR #7, modify `main`, or deploy PermitSignal.

## Humboldt Accela live validation and connector implementation

**Validated on:** 2026-12-10  
**Implementation branch:** `hardening/production-readiness-2026-12-08`

The public portal was probed from GitHub Actions. The landing page returned HTTP 200. The probe identified the actual WebForms navigation targets for the public Building and Planning and Administrative Permits search screens, navigated to both screens, and verified their live search controls.

A bounded date-range sample for **2026-12-03 through 2026-12-10** returned:

| Public module | Portal total | Records parsed and saved | Pages fetched | Completeness |
|---|---:|---:|---:|---|
| Building | 28 | 28 | 3 | Complete |
| Planning and Administrative Permits | 9 | 9 | 1 | Complete |
| **Total** | **37** | **37** | **4** | **Complete** |

The end-to-end GitHub Actions integration test completed successfully. It ran the CLI against an ephemeral SQLite database, parsed 37 records, and saved 37 evidence-linked opportunities. The workflow logs and artifacts contain aggregate counts and field metadata, not the individual permit records. The temporary database was not committed or deployed.

### Implemented

- `src/permitsignal/accela_probe.py`: bounded public portal discovery, module navigation, date-range probe, safe field-name reporting, response-size limits, same-host/agency-path redirect checks, and conservative request pacing.
- `src/permitsignal/accela.py`: header-based record parsing, public detail-link resolution, date normalization, WebForms pagination, duplicate suppression, and portal-total completeness checks.
- `src/permitsignal/models.py`: backward-compatible optional fields for external record ID, raw source status, record type, source system, filed date, expiration date, and parcel number.
- `src/permitsignal/cli.py`: `run-accela` command that saves normalized records into the existing SQLite opportunity store.
- `tests/test_accela_probe.py` and `tests/test_accela.py`: offline tests for portal structure, WebForms targets, date fields, result-grid mapping, pagination target parsing, evidence links, and opportunity conversion.
- `.github/workflows/humboldt-accela-probe.yml` and `.github/workflows/humboldt-accela-ingest.yml`: manual-only live validation workflows.

### Usage

```bash
permitsignal run-accela --module both
```

Defaults to the last seven days and up to ten result pages per module. Specify `--start-date`, `--end-date`, and `--max-pages` to narrow or extend the run. A capped portal total such as `100+` is not reported as complete; narrow the date window and rerun rather than treating partial results as exhaustive.

### Remaining validation gates

- Manually review at least 25 records for project relevance, source accuracy, duplicate behavior, and trade-match usefulness before using the results for outreach.
- Confirm how often relevant permit details such as parcel number, applicant, contractor, project valuation, and square footage are exposed only on detail pages. The current connector uses the search grid and preserves those fields only when present there; it does not yet crawl detail pages.
- Validate additional date windows and portal edge cases, including capped totals, empty results, and changed column labels.
- Keep the connector manually invoked until source reliability and customer value are demonstrated. No recurring schedule or production deployment is enabled.

The connector uses the Accela repository's reliability ideas but does not vendor or copy its code. The Municipal Permit Scraper remains a UI reference only.

## References

- Humboldt County Accela Support Resources: https://humboldtgov.org/2430/Accela-Support-Resources
- Humboldt County ACA Basic Search Quick Reference: https://humboldtgov.org/DocumentCenter/View/71649/Accela-Citizen-Access-ACA-Basic-Search-Quick-Reference
- Humboldt public ACA portal: https://aca-prod.accela.com/HUMBOLDT/Welcome.aspx
- Accela scraper source: https://github.com/mzhc1/building-permit-scraper
- Municipal scraper source: https://github.com/ramos333oz/Municipal-Permit-Scraper
- PermitSignal production-readiness review: [PRODUCTION_READINESS.md](../PRODUCTION_READINESS.md)
- PermitSignal product strategy: [PRODUCT_VISION.md](PRODUCT_VISION.md)
