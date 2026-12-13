import json
from pathlib import Path

from permitsignal.models import SourceSpec


def test_all_checked_in_source_manifests_validate_and_have_unique_ids() -> None:
    root = Path(__file__).resolve().parents[1] / "sources"
    ids: set[str] = set()
    manifests = sorted(root.glob("*.json"))
    assert manifests
    for manifest in manifests:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        assert data.get("schema_version") == 1
        for raw_source in data.get("sources", []):
            source = SourceSpec.model_validate(raw_source)
            assert source.id not in ids
            ids.add(source.id)
            assert all(url.scheme == "https" for url in source.urls)
