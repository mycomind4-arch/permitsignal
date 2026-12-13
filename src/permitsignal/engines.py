import importlib.util
import io
from pathlib import Path
import tempfile
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader

from .config import Settings
from .models import CrawledDocument
from .security import UnsafeTargetError, validate_public_url, validate_redirect_url


def engine_availability() -> dict[str, bool]:
    return {
        "crawl4ai": importlib.util.find_spec("crawl4ai") is not None,
        "docling": importlib.util.find_spec("docling") is not None,
        "paddleocr": importlib.util.find_spec("paddleocr") is not None,
    }


class DocumentTooLargeError(ValueError):
    pass


class UnsupportedDocumentError(ValueError):
    pass


class DocumentEngines:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self.transport = transport

    async def _get(self, url: str, allowed_hosts: set[str] | None = None) -> tuple[str, bytes, str]:
        current = validate_public_url(url)
        if self.settings.production and urlparse(current).scheme != "https":
            raise UnsafeTargetError("Production source URLs must use HTTPS")
        initial_host = (urlparse(current).hostname or "").lower().rstrip(".")
        hosts = {host.lower().rstrip(".") for host in allowed_hosts} if allowed_hosts else {initial_host}
        if initial_host not in hosts:
            raise UnsafeTargetError("Initial URL is outside the configured source hosts")
        timeout = httpx.Timeout(self.settings.request_timeout_seconds, connect=10.0)
        limits = httpx.Limits(max_connections=5, max_keepalive_connections=2)
        async with httpx.AsyncClient(
            timeout=timeout,
            limits=limits,
            transport=self.transport,
            follow_redirects=False,
            headers={"User-Agent": self.settings.user_agent, "Accept": "text/html,application/xhtml+xml,text/plain,application/pdf,*/*;q=0.1"},
        ) as client:
            for _ in range(6):
                async with client.stream("GET", current) as response:
                    if response.is_redirect:
                        location = response.headers.get("location")
                        if not location:
                            raise httpx.HTTPError("Redirect response did not include a location")
                        current = validate_redirect_url(current, location, hosts)
                        continue

                    response.raise_for_status()
                    content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                    content_length = response.headers.get("content-length")
                    if content_length:
                        try:
                            declared_size = int(content_length)
                        except ValueError as exc:
                            raise httpx.HTTPError("Invalid Content-Length header") from exc
                        if declared_size < 0:
                            raise httpx.HTTPError("Invalid Content-Length header")
                        if declared_size > self.settings.max_download_bytes:
                            raise DocumentTooLargeError("Document exceeds the configured download limit")

                    chunks: list[bytes] = []
                    total = 0
                    async for chunk in response.aiter_bytes():
                        total += len(chunk)
                        if total > self.settings.max_download_bytes:
                            raise DocumentTooLargeError("Document exceeds the configured download limit")
                        chunks.append(chunk)
                    body = b"".join(chunks)
                    final_url = str(response.url)
                    path = urlparse(final_url).path.lower()
                    is_pdf = content_type == "application/pdf" or path.endswith(".pdf")
                    if not is_pdf and content_type not in {"text/html", "application/xhtml+xml", "text/plain", ""}:
                        raise UnsupportedDocumentError(f"Unsupported content type: {content_type or 'unknown'}")
                    return final_url, body, content_type or ("application/pdf" if is_pdf else "text/html")
        raise httpx.TooManyRedirects("More than five redirects")

    async def crawl(self, url: str, allowed_hosts: set[str] | None = None) -> CrawledDocument:
        final_url, body, content_type = await self._get(url, allowed_hosts)
        is_pdf = "application/pdf" in content_type or urlparse(final_url).path.lower().endswith(".pdf")
        if is_pdf:
            return await self._parse_pdf(final_url, body)

        soup = BeautifulSoup(body, "html.parser")
        for element in soup(["script", "style", "noscript", "svg"]):
            element.decompose()
        title = soup.title.get_text(" ", strip=True) if soup.title else final_url
        links = {
            urljoin(final_url, anchor.get("href"))
            for anchor in soup.find_all("a", href=True)
            if anchor.get("href")
        }
        text = "\n".join(line.strip() for line in soup.get_text("\n").splitlines() if line.strip())
        return CrawledDocument(
            url=final_url,
            title=title[:500],
            text=text,
            content_type=content_type,
            discovered_links=sorted(links),
        )

    async def _parse_pdf(self, url: str, content: bytes) -> CrawledDocument:
        if engine_availability()["docling"]:
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "document.pdf"
                path.write_bytes(content)
                from docling.document_converter import DocumentConverter

                converted = DocumentConverter().convert(path)
                text = converted.document.export_to_markdown()
        else:
            reader = PdfReader(io.BytesIO(content))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)

        return CrawledDocument(
            url=url,
            title=url.rsplit("/", 1)[-1].split("?", 1)[0] or "Public document",
            text=text,
            content_type="application/pdf",
            discovered_links=[],
        )
