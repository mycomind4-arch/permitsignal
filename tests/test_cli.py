import json
from pathlib import Path

import pytest

from permitsignal.cli import export_opportunities


@pytest.mark.asyncio
async def test_export_writes_empty_inventory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    database = tmp_path / "test.db"
    monkeypatch.setenv("PERMITSIGNAL_DATABASE_PATH", str(database))
    from permitsignal.config import get_settings

    get_settings.cache_clear()
    json_path = tmp_path / "out" / "opportunities.json"
    csv_path = tmp_path / "out" / "opportunities.csv"

    assert await export_opportunities(str(json_path), str(csv_path), 100) == 0
    assert json.loads(json_path.read_text(encoding="utf-8")) == []
    assert csv_path.read_text(encoding="utf-8").startswith("id,jurisdiction,signal_type")
    get_settings.cache_clear()

