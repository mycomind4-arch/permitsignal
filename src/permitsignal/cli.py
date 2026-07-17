import argparse
import asyncio
import json
from pathlib import Path
import sys

from .config import get_settings
from .models import IngestRequest, SourceSpec
from .pipeline import IngestionPipeline
from .store import Store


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


def main() -> None:
    parser = argparse.ArgumentParser(prog="permitsignal")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run = subparsers.add_parser("run-sources", help="run each source in one or more JSON manifests once")
    run.add_argument("--manifest", required=True, nargs="+", help="one or more manifest paths")
    run.add_argument("--force", action="store_true")
    arguments = parser.parse_args()
    if arguments.command == "run-sources":
        try:
            code = asyncio.run(run_manifests(arguments.manifest, arguments.force))
        except Exception as exc:
            print(f"PermitSignal failed: {exc}", file=sys.stderr)
            code = 1
        raise SystemExit(code)


if __name__ == "__main__":
    main()
