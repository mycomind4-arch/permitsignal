import asyncio
from datetime import date

import pytest
from pydantic import ValidationError

import permitsignal.api as api


class FakeAccelaStore:
    def __init__(self):
        self.sources = []
        self.started = []
        self.finished = []

    async def save_source(self, source):
        self.sources.append(source.id)

    async def start_run(self, run_id, source_id, started_at):
        self.started.append((run_id, source_id, started_at))

    async def finish_run(self, run_id, documents, opportunities, errors):
        self.finished.append((run_id, documents, opportunities, errors))


def test_accela_request_has_strict_module_and_page_bounds():
    with pytest.raises(ValidationError):
        api.AccelaRunRequest(module="arbitrary-url")
    with pytest.raises(ValidationError):
        api.AccelaRunRequest(max_pages=11)
    assert api.AccelaRunRequest().module == "both"


@pytest.mark.asyncio
async def test_accela_route_uses_fixed_modules_and_persists_run(monkeypatch):
    fake_store = FakeAccelaStore()
    monkeypatch.setattr(api, "store", fake_store)
    monkeypatch.setattr(api, "ingestion_lock", asyncio.Lock())

    async def fake_search(module, start_date, end_date, max_pages):
        assert module == "Building"
        assert start_date == date(2026, 12, 1)
        assert end_date == date(2026, 12, 8)
        assert max_pages == 5
        return [], {"complete": True, "portal_total": 0, "pages_fetched": 1}

    monkeypatch.setattr(api, "search_humboldt_module", fake_search)
    result = await api.run_humboldt_accela(
        api.AccelaRunRequest(
            module="building",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 8),
            max_pages=5,
        )
    )
    assert result["complete"] is True
    assert result["records_parsed"] == 0
    assert fake_store.sources == ["humboldt-accela-building"]
    assert len(fake_store.started) == 1
    assert fake_store.finished[0][1:] == (0, 0, [])


@pytest.mark.asyncio
async def test_accela_route_rejects_invalid_date_ranges(monkeypatch):
    with pytest.raises(api.HTTPException) as reversed_dates:
        await api.run_humboldt_accela(
            api.AccelaRunRequest(
                module="building",
                start_date=date(2026, 12, 9),
                end_date=date(2026, 12, 8),
            )
        )
    assert reversed_dates.value.status_code == 422

    with pytest.raises(api.HTTPException) as too_wide:
        await api.run_humboldt_accela(
            api.AccelaRunRequest(
                module="building",
                start_date=date(2024, 1, 1),
                end_date=date(2026, 1, 1),
            )
        )
    assert too_wide.value.status_code == 422


@pytest.mark.asyncio
async def test_accela_endpoint_requires_api_key_in_production(monkeypatch):
    import httpx
    from permitsignal.config import Settings

    monkeypatch.setattr(
        api,
        "settings",
        Settings("production", ":memory:", "x" * 40, 5, "PermitSignal-test", 5, 1024, "INFO"),
    )
    transport = httpx.ASGITransport(app=api.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post("/v1/accela/run", json={"module": "building"})
    assert response.status_code == 401
    assert response.headers["cache-control"] == "no-store"
