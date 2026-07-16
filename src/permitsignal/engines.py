import importlib.util
import io
from pathlib import Path
import tempfile
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader

from .config import Settings
from .models import CrawledDocument
from .security import validate_public_url


def engine_availability() -> dict[str, bool]:
    return {
        "crawl4ai": importlib.util.find_spec("crawl4ai") is not None,
        "docling": importlib.util.find_spec("docling") is not None,
        "paddleocr": importlib.util.find_spec("paddleocr") is not None,
    }


class DocumentTooLargeError(ValueError):
    pass


class DocumentEngines:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def _get(self, url: str) -> tuple[str, bytes, str]:
        current = validate_public_url(url)
        async with httpx.AsyncClient(
            timeout=self.settings.request_timeout_seconds,
            follow_redirects=False,
            headers={"User-Agent": self.settings.user_agent},
        ) as client:
            for _ in range(6):
                response = await client.get(current)
                if response.is_redirect:
                    location = response.headers.get("location")
                    if not location:
                        raise httpx.HTTPError("Redirect response did not include a location")
                    current = validate_public_url(urljoin(current, location))
                    continue
                response.raise_for_status()
                body = response.content
                if len(body) > self.settings.max_download_bytes:
                    raise DocumentTooLargeError(
                        f"Document exceeded {self.settings.max_download_bytes} bytes"
                    )
                return str(response.url), body, response.headers.get("content-type", "").lower()
        raise httpx.TooManyRedirects("More than five redirects")

    async def crawl(self, url: str) -> CrawledDocument:
        final_url, body, content_type = await self._get(url)
        if "application/pdf" in content_type or final_url.lower().split("?", 1)[0].endswith(".pdf"):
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
            title=title,
            text=text,
            content_type=content_type or "text/html",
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

