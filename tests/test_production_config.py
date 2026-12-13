import pytest

from permitsignal.config import _cors_origins


def test_cors_origins_are_normalized_and_deduplicated() -> None:
    assert _cors_origins("https://app.example.com/, https://app.example.com", True) == (
        "https://app.example.com",
    )


def test_production_rejects_wildcard_cors() -> None:
    with pytest.raises(RuntimeError, match="Wildcard CORS"):
        _cors_origins("*", True)


def test_production_requires_https_cors_origins() -> None:
    with pytest.raises(RuntimeError, match="must use HTTPS"):
        _cors_origins("http://app.example.com", True)


@pytest.mark.parametrize(
    "origin",
    ["https://app.example.com/path", "https://user:pass@example.com", "javascript://bad"],
)
def test_rejects_invalid_cors_origins(origin: str) -> None:
    with pytest.raises(ValueError, match="Invalid CORS origin"):
        _cors_origins(origin, False)
