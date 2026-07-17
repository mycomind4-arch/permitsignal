from contextlib import asynccontextmanager
import csv
import io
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

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


async def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    if settings.api_key and x_api_key != settings.api_key:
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
    try:
        return await pipeline.run(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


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
    writer.writerows(items)
    return Response(stream.getvalue(), media_type="text/csv")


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
