import argparse
import asyncio
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from uuid import uuid4

from .config import get_settings
from .models import IngestRequest, SourceSpec
from .pipeline import IngestionPipeline
from .store import Store
from .accela import record_to_opportunity, search_humboldt_module, source_for_module


async def run_manifests(paths: list[str], force: bool) -> int:
    settings = get_settings()
    store = Store(settings.database_path)
    await store.initialize()
    pipeline = IngestionPipeline(settings, store)

    all_sources = []
    for p in paths:
        raw = json.loads(Path(p).read_text(encoding="utf-8"))
        sources = [SourceSpec.model_validate(item) for item in raw.get("sources", [])]
        if not sources:
            print(f"Warning: {p} contains no sources", file=sys.stderr)
        all_sources.extend(sources)

    if not all_sources:
        raise ValueError("No sources found in any manifest")

    failed = False
    for source in all_sources:
        result = await pipeline.run(IngestRequest(source=source, force=force))
        print(json.dumps({
            "run_id": result.run_id,
            "source": source.id,
            "documents": result.documents_processed,
            "opportunities": result.opportunities_found,
            "errors": result.errors,
        }))
        failed = failed or bool(result.errors)
    return 1 if failed else 0


def _cli_date(value: str | None, fallback: date) -> date:
    if value is None:
        return fallback
    for pattern in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(value, pattern).date()
        except ValueError:
            continue
    raise ValueError(f"Invalid date {value!r}; use YYYY-MM-DD or MM/DD/YYYY")


async def run_accela(
    module_option: str,
    start_value: str | None,
    end_value: str | None,
    max_pages: int,
) -> int:
    settings = get_settings()
    store = Store(settings.database_path)
    await store.initialize()

    today = date.today()
    start_date = _cli_date(start_value, today - timedelta(days=7))
    end_date = _cli_date(end_value, today)
    modules = (
        ["Building", "Planning and Administrative Permits"]
        if module_option == "both"
        else ["Building" if module_option == "building" else "Planning and Administrative Permits"]
    )
    failed = False

    for module in modules:
        source = source_for_module(module)
        await store.save_source(source)
        run_id = uuid4().hex
        await store.start_run(run_id, source.id, datetime.now(timezone.utc).isoformat())
        try:
            page_limit = min(max_pages, source.max_pages, settings.max_pages_per_run)
            records, summary = await search_humboldt_module(
                module, start_date, end_date, max_pages=page_limit
            )
            opportunities = [record_to_opportunity(record, source) for record in records]
            for opportunity in opportunities:
                await store.save_opportunity(opportunity)
            run_errors = [] if summary.get("complete") else [
                "Result set completeness could not be verified within the configured page limit."
            ]
            await store.finish_run(run_id, len(records), len(opportunities), run_errors)
            print(json.dumps({
                "run_id": run_id,
                "module": module,
                "source": source.id,
                "records_parsed": len(records),
                "opportunities_saved": len(opportunities),
                "portal_total": summary.get("portal_total"),
                "pages_fetched": summary.get("pages_fetched"),
                "complete": summary.get("complete", False),
                "date_range": {
                    "start": start_date.isoformat(),
                    "end": end_date.isoformat(),
                },
                "errors": run_errors,
            }))
            if run_errors:
                failed = True
        except Exception as exc:
            error_code = type(exc).__name__
            await store.finish_run(run_id, 0, 0, [error_code])
            print(json.dumps({
                "run_id": run_id,
                "module": module,
                "source": source.id,
                "records_parsed": 0,
                "opportunities_saved": 0,
                "complete": False,
                "errors": [error_code],
            }))
            failed = True
    return 1 if failed else 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="permitsignal")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run = subparsers.add_parser("run-sources", help="run each source in one or more JSON manifests once")
    run.add_argument("--manifest", required=True, nargs="+", help="one or more manifest paths")
    run.add_argument("--force", action="store_true")
    accela = subparsers.add_parser(
        "run-accela",
        help="ingest public Humboldt County Accela Building and Planning records",
    )
    accela.add_argument("--module", choices=["building", "planning", "both"], default="both")
    accela.add_argument("--start-date", help="YYYY-MM-DD or MM/DD/YYYY; defaults to 7 days ago")
    accela.add_argument("--end-date", help="YYYY-MM-DD or MM/DD/YYYY; defaults to today")
    accela.add_argument("--max-pages", type=int, default=10, choices=range(1, 101))
    arguments = parser.parse_args()
    try:
        if arguments.command == "run-sources":
            code = asyncio.run(run_manifests(arguments.manifest, arguments.force))
        else:
            code = asyncio.run(run_accela(
                arguments.module, arguments.start_date, arguments.end_date, arguments.max_pages
            ))
    except Exception as exc:
        print(f"PermitSignal failed: {exc}", file=sys.stderr)
        code = 1
    raise SystemExit(code)


if __name__ == "__main__":
    main()
