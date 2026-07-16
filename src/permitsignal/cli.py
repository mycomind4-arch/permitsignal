import argparse
import asyncio
import csv
import json
from pathlib import Path
import sys

from .config import get_settings
from .models import IngestRequest, SourceSpec
from .pipeline import IngestionPipeline
from .store import Store


async def run_manifest(path: str, force: bool) -> int:
    settings = get_settings()
    store = Store(settings.database_path)
    await store.initialize()
    pipeline = IngestionPipeline(settings, store)
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    sources = [SourceSpec.model_validate(item) for item in raw.get("sources", [])]
    if not sources:
        raise ValueError("Manifest must contain at least one source")

    failed = False
    for source in sources:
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


async def export_opportunities(json_path: str, csv_path: str, limit: int) -> int:
    settings = get_settings()
    store = Store(settings.database_path)
    await store.initialize()
    items = await store.list_opportunities(limit)

    json_output = Path(json_path)
    csv_output = Path(csv_path)
    json_output.parent.mkdir(parents=True, exist_ok=True)
    csv_output.parent.mkdir(parents=True, exist_ok=True)
    json_output.write_text(json.dumps(items, indent=2) + "\n", encoding="utf-8")

    fields = [
        "id", "jurisdiction", "signal_type", "title", "project_name", "address",
        "applicant", "developer", "architect", "contractor", "project_value", "units",
        "square_feet", "deadline", "phase", "confidence", "evidence_url", "last_seen_at",
    ]
    with csv_output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(items)
    print(json.dumps({"exported": len(items), "json": str(json_output), "csv": str(csv_output)}))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="permitsignal")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run = subparsers.add_parser("run-sources", help="run each source in a JSON manifest once")
    run.add_argument("--manifest", required=True)
    run.add_argument("--force", action="store_true")
    export = subparsers.add_parser(
        "export-opportunities", help="export stored opportunities as JSON and CSV"
    )
    export.add_argument("--json", required=True, dest="json_path")
    export.add_argument("--csv", required=True, dest="csv_path")
    export.add_argument("--limit", type=int, default=10000)
    arguments = parser.parse_args()
    if arguments.command == "run-sources":
        try:
            code = asyncio.run(run_manifest(arguments.manifest, arguments.force))
        except Exception as exc:
            print(f"PermitSignal failed: {exc}", file=sys.stderr)
            code = 1
        raise SystemExit(code)
    if arguments.command == "export-opportunities":
        try:
            code = asyncio.run(
                export_opportunities(arguments.json_path, arguments.csv_path, arguments.limit)
            )
        except Exception as exc:
            print(f"PermitSignal export failed: {exc}", file=sys.stderr)
            code = 1
        raise SystemExit(code)


if __name__ == "__main__":
    main()
