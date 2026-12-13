from contextlib import asynccontextmanager
import asyncio
import csv
import hmac
import io
import logging
import os
from pathlib import Path
import sys

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .engines import engine_availability
from .models import HealthResponse, IngestRequest, IngestResponse, SignalType, SourceSpec
from .pipeline import IngestionPipeline
from .store import Store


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
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows({key: _csv_safe(value) for key, value in item.items()} for item in items)
    return Response(
        stream.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="permitsignal-opportunities.csv"'},
    )


def _csv_safe(value):
    if isinstance(value, str) and (value.startswith(("\t", "\r", "\n")) or value.lstrip(" \t\r\n").startswith(("=", "+", "-", "@"))):
        return "'" + value
    return value


_safe_csv_value = _csv_safe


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
