from permitsignal.pipeline import is_relevant_link


def test_relevant_link_detection_handles_civic_engage_and_document_center() -> None:
    assert is_relevant_link("https://humboldtgov.org/Bids.aspx?bidID=668", [])
    assert is_relevant_link("https://humboldtgov.org/DocumentCenter/View/151841", [])
    assert is_relevant_link("https://humboldtgov.org/files/project.pdf", [])
    assert not is_relevant_link("https://humboldtgov.org/parks/summer-hours", ["multifamily"])

