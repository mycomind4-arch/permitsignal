from pathlib import Path

import pytest

from permitsignal.models import CrawledDocument, SourceSpec
from permitsignal.store import Store


@pytest.mark.asyncio
async def test_document_change_detection(tmp_path: Path) -> None:
    store = Store(str(tmp_path / "test.db"))
    await store.initialize()
    source = SourceSpec(
        id="test-source", name="Test", jurisdiction="Test, CA", urls=["https://example.com"]
    )
    await store.save_source(source)
    document = CrawledDocument(
        url="https://example.com/a", title="A", text="first", content_type="text/html"
    )

    assert await store.save_document(source.id, document) == (True, True)
    assert await store.save_document(source.id, document) == (False, False)
    changed = document.model_copy(update={"text": "second"})
    assert await store.save_document(source.id, changed) == (False, True)

