from pathlib import Path


WORKFLOW = Path(".github/workflows/humboldt-live-run.yml")


def workflow_text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def test_humboldt_pilot_is_bounded_to_one_manifest() -> None:
    text = workflow_text()

    assert "sources/humboldt-county.json" in text
    assert "sources/sonoma-county.json" not in text
    assert "sources/mendocino-county.json" not in text
    assert "sources/san-luis-obispo-county.json" not in text


def test_humboldt_pilot_preserves_evidence_but_fails_visibly() -> None:
    text = workflow_text()

    assert "|| true" not in text
    assert 'status=$?' in text
    assert 'private-ingestion.log' in text
    assert 'Raw output is not published' in text
    assert "if: always()" in text
    assert "actions/upload-artifact@v4" in text
    assert "Enforce ingestion result" in text
    assert 'exit "${INGEST_EXIT_CODE:-1}"' in text


def test_humboldt_pilot_does_not_push_evidence_branches() -> None:
    text = workflow_text()

    assert "contents: read" in text
    assert "contents: write" not in text
    assert "git push" not in text
    assert "git checkout -b evidence/" not in text
