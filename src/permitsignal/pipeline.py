from datetime import datetime, timezone
from urllib.parse import urlparse
from uuid import uuid4

from .config import Settings
from .engines import DocumentEngines
from .extractor import extract_opportunity
from .models import IngestRequest, IngestResponse, Opportunity
from .security import UnsafeTargetError, allowed_source_hosts, validate_discovered_link
from .store import Store


RELEVANT_DOCUMENT_SUFFIXES = (".pdf", ".doc", ".docx", ".xls", ".xlsx")
RELEVANT_LINK_TOKENS = (
    "agenda", "bid", "documentcenter", "permit", "planning", "proposal", "rfp", "rfq",
)


def is_relevant_link(url: str, keywords: list[str]) -> bool:
    lowered = url.lower()
    path = urlparse(url).path.lower()
    return (
        path.endswith(RELEVANT_DOCUMENT_SUFFIXES)
        or any(token in lowered for token in RELEVANT_LINK_TOKENS)
        or any(keyword in lowered for keyword in keywords)
    )


class IngestionPipeline:
    def __init__(self, settings: Settings, store: Store):
        self.settings = settings
        self.store = store
        self.engines = DocumentEngines(settings)

    async def run(self, request: IngestRequest) -> IngestResponse:
        source = request.source
        if not source.active:
            raise ValueError(f"Source {source.id} is inactive")
        limit = min(request.max_pages or source.max_pages, self.settings.max_pages_per_run)
        queue = [str(url) for url in source.urls]
        hosts = allowed_source_hosts(queue)
        seen: set[str] = set()
        documents_processed = 0
        documents_unchanged = 0
        opportunities: list[Opportunity] = []
        errors: list[str] = []
        run_id = uuid4().hex
        started_at = datetime.now(timezone.utc).isoformat()

        await self.store.save_source(source)
        await self.store.start_run(run_id, source.id, started_at)

        while queue and documents_processed < limit:
            requested_url = queue.pop(0)
            if requested_url in seen:
                continue
            seen.add(requested_url)
            try:
                document = await self.engines.crawl(requested_url)
                documents_processed += 1
                _, changed = await self.store.save_document(source.id, document)
                if not changed and not request.force:
                    documents_unchanged += 1
                else:
                    opportunity = extract_opportunity(document, source)
                    if opportunity:
                        opportunities.append(await self.store.save_opportunity(opportunity))

                for raw_link in document.discovered_links:
                    if not is_relevant_link(raw_link, source.keywords):
                        continue
                    try:
                        link = validate_discovered_link(document.url, raw_link, hosts)
                    except UnsafeTargetError:
                        continue
                    if link not in seen and link not in queue:
                        queue.append(link)
            except Exception as exc:
                errors.append(f"{requested_url}: {type(exc).__name__}: {exc}")

        unique = {item.id: item for item in opportunities}
        results = list(unique.values())
        await self.store.finish_run(run_id, documents_processed, len(results), errors)
        return IngestResponse(
            run_id=run_id,
            source=source,
            documents_processed=documents_processed,
            documents_unchanged=documents_unchanged,
            opportunities_found=len(results),
            opportunities=results,
            errors=errors,
        )
