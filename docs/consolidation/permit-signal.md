# Legacy `permit-signal` consolidation

Date: 2026-07-18

Canonical repository: `mycomind4-arch/permitsignal`

The earlier `mycomind4-arch/permit-signal` repository was reviewed before consolidation. Its core FastAPI, crawler-adapter, extraction, SQLite, Docker, security-test, and upstream-attribution concepts are already represented—and extended—in this repository.

The canonical `permitsignal` implementation additionally includes:

- source manifests and repeatable monitored runs;
- content hashing and change detection;
- API-key enforcement for production deployments;
- evidence-linked run history and statistics;
- a browser operations interface;
- multi-manifest and multi-county execution;
- broader regression and CI coverage.

No legacy source file was copied merely to preserve duplication. The older repository remains a historical reference only and should not receive feature or deployment changes.

## Source-of-truth rule

All future PermitSignal product, crawler, schema, deployment, security, and documentation work belongs in this repository.
