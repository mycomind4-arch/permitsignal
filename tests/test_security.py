from unittest.mock import patch

import pytest

from permitsignal.security import UnsafeTargetError, validate_discovered_link, validate_public_url


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd", "http://localhost:8000", "http://127.0.0.1/private",
        "http://10.0.0.5/internal", "https://user:pass@example.com/private",
        "https://example.com:8443/private",
    ],
)
def test_rejects_non_public_targets(url: str) -> None:
    with pytest.raises(UnsafeTargetError):
        validate_public_url(url)


@patch("permitsignal.security.validate_public_url", side_effect=lambda value: value)
def test_discovered_links_must_stay_on_source_host(_: object) -> None:
    with pytest.raises(UnsafeTargetError):
        validate_discovered_link(
            "https://city.example.gov/bids", "https://evil.example/bid.pdf", {"city.example.gov"}
        )
    assert validate_discovered_link(
        "https://city.example.gov/bids", "/docs/bid.pdf", {"city.example.gov"}
    ) == "https://city.example.gov/docs/bid.pdf"

