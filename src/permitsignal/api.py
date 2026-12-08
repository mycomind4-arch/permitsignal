import csv
from contextlib import asynccontextmanager
import io
import logging
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .engines import engine_availability
from .models import HealthResponse, IngestRequest, IngestResponse, SignalType, SourceSpec
from .pipeline import IngestionPipeline
from .store import Store


logger = logging.getLogger(__name__)
settings = get_settings()
store = Store(settings.database_path)
pipeline = IngestionPipeline(settings, store)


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
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if settings.production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


async def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    if settings.api_key and x_api_key != settings.api_key:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


def _safe_csv_value(value):
    if isinstance(value, str) and value.lstrip(" \\t\\r\\n").startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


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
    try:
        return await pipeline.run(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception:
        logger.exception("Ingestion failed for source %s", request.source.id)
        raise HTTPException(status_code=502, detail="Ingestion failed; check server logs") from None


@app.get("/v1/opportunities", dependencies=[Depends(require_api_key)])
async def opportunities(
    limit: int = Query(default=100, ge=1, le=500),
    jurisdiction: str | None = None,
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
        "applicant", "developer", "architect", "contractor", "project_value", "units",
        "square_feet", "deadline", "phase", "confidence", "evidence_url", "last_seen_at",
    ]
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(
        {key: _safe_csv_value(value) for key, value in item.items()}
        for item in items
    )
    return Response(
        stream.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="permitsignal-opportunities.csv"'},
    )


@app.get("/v1/runs", dependencies=[Depends(require_api_key)])
async def runs(limit: int = Query(default=50, ge=1, le=500)) -> list[dict]:
    return await store.list_runs(limit)


@app.get("/v1/stats", dependencies=[Depends(require_api_key)])
async def stats() -> dict:
    return await store.stats()


# ─── Static frontend ───
static_dir = Path(__file__).resolve().parent.parent.parent / "static"
if static_dir.is_dir():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/")
async def root():
    index = static_dir / "index.html"
    if index.is_file():
        return FileResponse(str(index))
    return {"name": "PermitSignal API", "version": "0.3.0", "docs": "/docs"}
