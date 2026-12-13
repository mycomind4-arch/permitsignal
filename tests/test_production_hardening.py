import httpx
import pytest

from permitsignal.config import Settings, get_settings
from permitsignal.engines import DocumentEngines, DocumentTooLargeError
from permitsignal.security import UnsafeTargetError, validate_redirect_url, validate_public_url


def test_production_requires_long_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("PERMITSIGNAL_ENV", "production")
    monkeypatch.setenv("PERMITSIGNAL_API_KEY", "too-short")
    with pytest.raises(RuntimeError, match="32 characters"):
        get_settings()
    get_settings.cache_clear()


def test_production_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("PERMITSIGNAL_ENV", "production")
    monkeypatch.delenv("PERMITSIGNAL_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="required"):
        get_settings()
    get_settings.cache_clear()


def test_redirects_cannot_leave_source_hosts_or_downgrade_tls(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("permitsignal.security.validate_public_url", lambda url: url)
    with pytest.raises(UnsafeTargetError, match="configured source hosts"):
        validate_redirect_url("https://city.example.gov/bids", "https://other.example.gov/file", {"city.example.gov"})
    with pytest.raises(UnsafeTargetError, match="downgrade"):
        validate_redirect_url("https://city.example.gov/bids", "http://city.example.gov/file", {"city.example.gov"})


def test_rejects_mismatched_standard_ports() -> None:
    with pytest.raises(UnsafeTargetError, match="scheme and port"):
        validate_public_url("https://example.com:80/path")


@pytest.mark.asyncio
async def test_declared_download_limit_is_checked_before_body_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("permitsignal.engines.validate_public_url", lambda url: url)
    settings = Settings("test", ":memory:", None, 5, "PermitSignal-test", 5, 1024, "INFO")

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/html", "content-length": "2048"}, content=b"x" * 2048)

    engines = DocumentEngines(settings, transport=httpx.MockTransport(handler))
    with pytest.raises(DocumentTooLargeError):
        await engines._get("https://example.com/page")


class OversizedStream(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield b"x" * 2048

    async def aclose(self) -> None:
        return None


@pytest.mark.asyncio
async def test_streamed_download_limit_is_enforced_without_content_length(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("permitsignal.engines.validate_public_url", lambda url: url)
    settings = Settings("test", ":memory:", None, 5, "PermitSignal-test", 5, 1024, "INFO")

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/html"}, stream=OversizedStream())

    engines = DocumentEngines(settings, transport=httpx.MockTransport(handler))
    with pytest.raises(DocumentTooLargeError):
        await engines._get("https://example.com/page")


@pytest.mark.asyncio
async def test_api_security_headers_and_production_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx
    from fastapi import HTTPException
    import permitsignal.api as api

    key = "a" * 40
    monkeypatch.setattr(
        api,
        "settings",
        Settings("production", ":memory:", key, 5, "PermitSignal-test", 5, 1024, "INFO"),
    )
    transport = httpx.ASGITransport(app=api.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/health")
        assert response.status_code == 200
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
        assert "default-src 'self'" in response.headers["content-security-policy"]
        assert "access-control-allow-origin" not in response.headers

        protected = await client.get("/v1/stats")
        assert protected.status_code == 401
        assert protected.headers["cache-control"] == "no-store"

    with pytest.raises(HTTPException) as error:
        await api.require_api_key(None)
    assert error.value.status_code == 401
    await api.require_api_key(key)


def test_csv_export_neutralizes_spreadsheet_formulas() -> None:
    from permitsignal.csv_export import safe_csv_cell

    assert safe_csv_cell("=HYPERLINK('https://evil.example')") == "'=HYPERLINK('https://evil.example')"
    assert safe_csv_cell("  +1+1") == "'  +1+1"
    assert safe_csv_cell("ordinary text") == "ordinary text"


@pytest.mark.asyncio
async def test_production_crawler_requires_https(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("permitsignal.engines.validate_public_url", lambda url: url)
    settings = Settings("production", ":memory:", "a" * 40, 5, "PermitSignal-test", 5, 1024, "INFO")
    engines = DocumentEngines(settings, transport=httpx.MockTransport(lambda request: httpx.Response(200)))
    with pytest.raises(UnsafeTargetError, match="must use HTTPS"):
        await engines._get("http://example.com/page")


@pytest.mark.asyncio
async def test_current_pypdf_version_parses_a_real_pdf_document() -> None:
    from io import BytesIO
    from pypdf import PdfWriter

    settings = Settings("test", ":memory:", None, 5, "PermitSignal-test", 5, 1024, "INFO")
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    buffer = BytesIO()
    writer.write(buffer)

    document = await DocumentEngines(settings)._parse_pdf("https://example.com/test.pdf", buffer.getvalue())
    assert document.content_type == "application/pdf"
    assert document.url.endswith("test.pdf")


def test_crawler_rejects_initial_hosts_outside_source_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("permitsignal.engines.validate_public_url", lambda url: url)
    settings = Settings("test", ":memory:", None, 5, "PermitSignal-test", 5, 1024, "INFO")
    engines = DocumentEngines(settings, transport=httpx.MockTransport(lambda request: httpx.Response(200)))

    with pytest.raises(UnsafeTargetError, match="outside the configured source hosts"):
        import asyncio
        asyncio.run(engines._get("https://unlisted.example/page", {"approved.example"}))


def test_production_rejects_non_ascii_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("PERMITSIGNAL_ENV", "production")
    monkeypatch.setenv("PERMITSIGNAL_API_KEY", "é" * 40)
    with pytest.raises(ValueError, match="ASCII"):
        get_settings()
    get_settings.cache_clear()
