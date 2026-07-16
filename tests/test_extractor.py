from permitsignal.extractor import extract_opportunity
from permitsignal.models import CrawledDocument, SignalType, SourceSpec


def source() -> SourceSpec:
    return SourceSpec(
        id="test-city-bids",
        name="Test City",
        jurisdiction="Test City, CA",
        source_type="bids",
        urls=["https://example.com/bids"],
        keywords=["invitation to bid", "contractor", "roofing"],
    )


def test_extracts_structured_bid_with_evidence() -> None:
    document = CrawledDocument(
        url="https://example.com/bids/roof.pdf",
        title="Civic Center Roof Replacement",
        text="""Bid Title: Civic Center Roof Replacement
        Notice inviting bids from qualified contractors.
        Project Name: Civic Center Roof Replacement
        General Contractor: To be selected
        Project Value: $1,250,000
        Location: 825 Fifth Street, Eureka, CA 95501
        Proposals Due: July 31, 2026 at 4:00 PM
        Work includes roofing, electrical, and fire alarm improvements.""",
        content_type="application/pdf",
    )

    result = extract_opportunity(document, source())

    assert result is not None
    assert result.signal_type == SignalType.BID
    assert result.project_value == 1_250_000
    assert result.address == "825 Fifth Street, Eureka, CA 95501"
    assert result.contractor == "To be selected"
    assert result.phase == "bidding"
    assert result.relevant_trades == ["electrical", "fire protection", "roofing"]
    assert result.document_hash == document.content_hash
    assert result.confidence >= 0.75


def test_extracts_units_and_square_feet() -> None:
    document = CrawledDocument(
        url="https://example.com/planning/68-units",
        title="Harbor Apartments",
        text="""Planning Commission public hearing for Harbor Apartments.
        Applicant: Harbor Housing LLC
        Developer: North Coast Development
        Architect: Redwood Design Studio
        Proposal includes 68 residential units and 92,500 square feet.
        The project requires design review and a conditional use permit.""",
        content_type="text/html",
    )
    planning_source = source().model_copy(update={"source_type": "planning"})

    result = extract_opportunity(document, planning_source)

    assert result is not None
    assert result.units == 68
    assert result.square_feet == 92_500
    assert result.applicant == "Harbor Housing LLC"
    assert result.developer == "North Coast Development"
    assert result.architect == "Redwood Design Studio"


def test_ignores_unmatched_page() -> None:
    document = CrawledDocument(
        url="https://example.com/library",
        title="Library hours",
        text="The library is open Monday through Friday.",
        content_type="text/html",
    )
    assert extract_opportunity(document, source()) is None

