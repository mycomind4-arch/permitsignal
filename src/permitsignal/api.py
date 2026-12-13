from contextlib import asynccontextmanager
import asyncio
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4
import hmac
import logging
import os
from pathlib import Path
import sys

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from pydantic import BaseModel, Field
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .accela import record_to_opportunity, search_humboldt_module, source_for_module
from .config import get_settings
from .csv_export import opportunities_to_csv
from .engines import engine_availability
from .models import HealthResponse, IngestRequest, IngestResponse, SignalType, SourceSpec
from .pipeline import IngestionPipeline
from .store import Store


class AccelaRunRequest(BaseModel):
    module: str = Field(default="both", pattern=r"^(building|planning|both)$")
    start_date: date | None = None
    end_date: date | None = None
    max_pages: int = Field(default=10, ge=1, le=10)


logger = logging.getLogger("permitsignal.api")
settings = get_settings()
store = Store(settings.database_path)
pipeline = IngestionPipeline(settings, store)
ingestion_lock = asyncio.Lock()


@asynccontextmanager
async def lifespan(_: FastAPI):
    await store.initialize()
    yield


app = FastAPI(
    title="PermitSignal API",
    version="0.3.0",
    description="Evidence-linked local permit, planning, and public opportunity intelligence.",
    lifespan=lifespan,
)

if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-API-Key"],
        allow_credentials=False,
        max_age=600,
    )


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if settings.production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if request.url.path.startswith("/v1/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; connect-src 'self'; base-uri 'self'; "
        "form-action 'self'; frame-ancestors 'none'"
    )
    return response


async def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    if settings.production and not settings.api_key:
        logger.error("Production API key is missing; refusing protected request")
        raise HTTPException(status_code=503, detail="Service authentication is not configured")
    if settings.api_key and not hmac.compare_digest(x_api_key or "", settings.api_key):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok", environment=settings.env, engines=engine_availability())


@app.post("/v1/sources", dependencies=[Depends(require_api_key)])
async def save_source(source: SourceSpec) -> dict[str, str]:
    await store.save_source(source)
    return {"id": source.id, "status": "saved"}


@app.get("/v1/sources", dependencies=[Depends(require_api_key)])
async def sources() -> list[dict]:
    return await store.list_sources()


@app.post("/v1/ingest", response_model=IngestResponse, dependencies=[Depends(require_api_key)])
async def ingest(request: IngestRequest) -> IngestResponse:
    if ingestion_lock.locked():
        raise HTTPException(status_code=429, detail="An ingestion is already running. Try again shortly.")
    try:
        async with ingestion_lock:
            return await pipeline.run(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Ingestion request failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=502, detail="Ingestion failed. Check the run log for details.") from None


@app.post("/v1/accela/run", dependencies=[Depends(require_api_key)])
async def run_humboldt_accela(request: AccelaRunRequest) -> dict:
    """Run the fixed Humboldt Accela public connector with strict page/module bounds."""
    start_date = request.start_date or (date.today() - timedelta(days=7))
    end_date = request.end_date or date.today()
    if start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date must be on or before end_date")
    if (end_date - start_date).days > 366:
        raise HTTPException(status_code=422, detail="Date range cannot exceed 366 days")
    modules = (
        ["Building", "Planning and Administrative Permits"]
        if request.module == "both"
        else ["Building" if request.module == "building" else "Planning and Administrative Permits"]
    )
    if ingestion_lock.locked():
        raise HTTPException(
            status_code=429, detail="An ingestion is already running. Try again shortly."
        )

    results = []
    async with ingestion_lock:
        for module in modules:
            source = source_for_module(module)
            run_id = uuid4().hex
            await store.save_source(source)
            await store.start_run(run_id, source.id, datetime.now(timezone.utc).isoformat())
            try:
                records, summary = await search_humboldt_module(
                    module, start_date, end_date, max_pages=request.max_pages
                )
                for record in records:
                    await store.save_opportunity(record_to_opportunity(record, source))
                run_errors = (
                    []
                    if summary.get("complete")
                    else ["Result completeness was not verified within the configured page limit."]
                )
                await store.finish_run(run_id, len(records), len(records), run_errors)
                results.append(
                    {
                        "module": module,
                        "records_parsed": len(records),
                        "opportunities_saved": len(records),
                        "portal_total": summary.get("portal_total"),
                        "pages_fetched": summary.get("pages_fetched", 0),
                        "complete": bool(summary.get("complete")),
                        "errors": run_errors,
                    }
                )
            except Exception as exc:
                error_code = type(exc).__name__
                logger.warning("Accela module run failed (%s)", error_code)
                await store.finish_run(run_id, 0, 0, [error_code])
                results.append(
                    {
                        "module": module,
                        "records_parsed": 0,
                        "opportunities_saved": 0,
                        "pages_fetched": 0,
                        "complete": False,
                        "errors": [error_code],
                    }
                )
    return {
        "jurisdiction": "Humboldt County, California",
        "date_range": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "max_pages_per_module": request.max_pages,
        "results": results,
        "records_parsed": sum(item["records_parsed"] for item in results),
        "opportunities_saved": sum(item["opportunities_saved"] for item in results),
        "complete": all(item["complete"] for item in results),
    }


@app.get("/v1/opportunities", dependencies=[Depends(require_api_key)])
async def opportunities(
    limit: int = Query(default=100, ge=1, le=500),
    jurisdiction: str | None = Query(default=None, max_length=160),
    signal_type: SignalType | None = None,
) -> list[dict]:
    return await store.list_opportunities(
        limit, jurisdiction, signal_type.value if signal_type else None
    )


@app.get("/v1/opportunities.csv", dependencies=[Depends(require_api_key)])
async def opportunity_export(limit: int = Query(default=500, ge=1, le=5000)) -> Response:
    items = await store.list_opportunities(limit)
    fields = [
        "id", "jurisdiction", "signal_type", "title", "project_name", "address",
        "applicant", "developer", "architect", "contractor", "external_record_id",
        "raw_record_status", "record_type", "source_system", "filed_date", "expiration_date",
        "parcel_number", "project_value", "units", "square_feet", "deadline", "phase",
        "confidence", "evidence_url", "last_seen_at",
    ]
    return Response(
        opportunities_to_csv(items, fields),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="permitsignal-opportunities.csv"',
            "Cache-Control": "no-store",
        },
    )


@app.get("/v1/runs", dependencies=[Depends(require_api_key)])
async def runs(limit: int = Query(default=50, ge=1, le=500)) -> list[dict]:
    return await store.list_runs(limit)


@app.get("/v1/stats", dependencies=[Depends(require_api_key)])
async def stats() -> dict:
    return await store.stats()


def resolve_static_dir() -> Path:
    configured = os.getenv("PERMITSIGNAL_STATIC_DIR", "").strip()
    candidates = [Path(configured)] if configured else []
    candidates.extend([
        Path.cwd() / "static",
        Path(sys.prefix) / "share" / "permitsignal" / "static",
        Path(__file__).resolve().parents[2] / "static",
    ])
    return next((candidate for candidate in candidates if candidate.is_dir()), candidates[0] if candidates else Path.cwd() / "static")


static_dir = resolve_static_dir()
if static_dir.is_dir():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/")
async def root():
    index = static_dir / "index.html"
    if index.is_file():
        return FileResponse(str(index), headers={"Cache-Control": "no-cache"})
    return {"name": "PermitSignal API", "version": "0.3.0", "docs": "/docs"}
