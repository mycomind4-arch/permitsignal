from permitsignal.models import CrawledDocument, SourceSpec


def test_document_hash_ignores_whitespace_changes() -> None:
    first = CrawledDocument(url="https://example.com", title="x", text="one  two", content_type="text/html")
    second = CrawledDocument(url="https://example.com", title="x", text="one\n two", content_type="text/html")
    assert first.content_hash == second.content_hash


def test_source_normalizes_keywords() -> None:
    source = SourceSpec(
        id="example-source", name="Example", jurisdiction="Example, CA",
        urls=["https://example.com"], keywords=[" Permit ", "permit", "BID"],
    )
    assert source.keywords == ["bid", "permit"]



def test_document_hash_includes_title_changes() -> None:
    first = CrawledDocument(url="https://example.com", title="First title", text="same text", content_type="text/html")
    second = CrawledDocument(url="https://example.com", title="Updated title", text="same text", content_type="text/html")
    assert first.content_hash != second.content_hash
