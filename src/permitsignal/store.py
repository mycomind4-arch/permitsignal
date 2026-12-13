import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

from .models import CrawledDocument, Opportunity, OpportunityState, SourceSpec


SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS sources (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, jurisdiction TEXT NOT NULL,
  source_type TEXT NOT NULL, spec_json TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
  url TEXT PRIMARY KEY, source_id TEXT NOT NULL, title TEXT NOT NULL,
  content_type TEXT NOT NULL, content_hash TEXT NOT NULL, fetched_at TEXT NOT NULL,
  FOREIGN KEY(source_id) REFERENCES sources(id)
);
CREATE TABLE IF NOT EXISTS opportunities (
  id TEXT PRIMARY KEY, source_id TEXT NOT NULL, jurisdiction TEXT NOT NULL,
  signal_type TEXT NOT NULL, title TEXT NOT NULL, evidence_url TEXT NOT NULL,
  document_hash TEXT NOT NULL, confidence REAL NOT NULL, payload_json TEXT NOT NULL,
  first_seen_at TEXT NOT NULL, last_seen_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  FOREIGN KEY(source_id) REFERENCES sources(id)
);
CREATE INDEX IF NOT EXISTS idx_opportunities_jurisdiction ON opportunities(jurisdiction);
CREATE INDEX IF NOT EXISTS idx_opportunities_type ON opportunities(signal_type);
CREATE TABLE IF NOT EXISTS opportunity_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, opportunity_id TEXT NOT NULL,
  state TEXT NOT NULL, document_hash TEXT NOT NULL, observed_at TEXT NOT NULL,
  FOREIGN KEY(opportunity_id) REFERENCES opportunities(id)
);
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, source_id TEXT NOT NULL, started_at TEXT NOT NULL,
  completed_at TEXT, documents_processed INTEGER NOT NULL DEFAULT 0,
  opportunities_found INTEGER NOT NULL DEFAULT 0, errors_json TEXT NOT NULL DEFAULT '[]'
);
"""


class Store:
    def __init__(self, database_path: str):
        self.database_path = database_path

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=10000")
        return connection

    async def initialize(self) -> None:
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)

        def operation() -> None:
            with self._connect() as connection:
                connection.executescript(SCHEMA)

        await asyncio.to_thread(operation)

    async def save_source(self, source: SourceSpec) -> None:
        now = datetime.now(timezone.utc).isoformat()

        def operation() -> None:
            with self._connect() as connection:
                connection.execute(
                    """INSERT INTO sources VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET name=excluded.name,
                    jurisdiction=excluded.jurisdiction, source_type=excluded.source_type,
                    spec_json=excluded.spec_json, updated_at=excluded.updated_at""",
                    (source.id, source.name, source.jurisdiction, source.source_type.value, source.model_dump_json(), now),
                )

        await asyncio.to_thread(operation)

    async def save_document(self, source_id: str, document: CrawledDocument) -> tuple[bool, bool]:
        def operation() -> tuple[bool, bool]:
            with self._connect() as connection:
                existing = connection.execute(
                    "SELECT content_hash FROM documents WHERE url=?", (document.url,)
                ).fetchone()
                is_new = existing is None
                changed = is_new or existing["content_hash"] != document.content_hash
                connection.execute(
                    """INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(url) DO UPDATE SET source_id=excluded.source_id,
                    title=excluded.title, content_type=excluded.content_type,
                    content_hash=excluded.content_hash, fetched_at=excluded.fetched_at""",
                    (document.url, source_id, document.title, document.content_type,
                     document.content_hash, document.fetched_at.isoformat()),
                )
                return is_new, changed

        return await asyncio.to_thread(operation)

    async def save_opportunity(self, opportunity: Opportunity) -> Opportunity:
        now = datetime.now(timezone.utc)

        def operation() -> Opportunity:
            with self._connect() as connection:
                existing = connection.execute(
                    "SELECT document_hash, first_seen_at FROM opportunities WHERE id=?",
                    (opportunity.id,),
                ).fetchone()
                state = (
                    OpportunityState.NEW if existing is None
                    else OpportunityState.UPDATED if existing["document_hash"] != opportunity.document_hash
                    else OpportunityState.UNCHANGED
                )
                first_seen = opportunity.first_seen_at if existing is None else datetime.fromisoformat(existing["first_seen_at"])
                saved = opportunity.model_copy(update={
                    "state": state, "first_seen_at": first_seen, "last_seen_at": now
                })
                connection.execute(
                    """INSERT INTO opportunities VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET signal_type=excluded.signal_type,
                    title=excluded.title, document_hash=excluded.document_hash,
                    confidence=excluded.confidence, payload_json=excluded.payload_json,
                    last_seen_at=excluded.last_seen_at, updated_at=excluded.updated_at""",
                    (saved.id, saved.source_id, saved.jurisdiction, saved.signal_type.value,
                     saved.title, saved.evidence_url, saved.document_hash, saved.confidence,
                     saved.model_dump_json(), saved.first_seen_at.isoformat(),
                     saved.last_seen_at.isoformat(), now.isoformat()),
                )
                if state != OpportunityState.UNCHANGED:
                    connection.execute(
                        "INSERT INTO opportunity_events(opportunity_id,state,document_hash,observed_at) VALUES (?,?,?,?)",
                        (saved.id, state.value, saved.document_hash, now.isoformat()),
                    )
                return saved

        return await asyncio.to_thread(operation)

    async def start_run(self, run_id: str, source_id: str, started_at: str) -> None:
        def operation() -> None:
            with self._connect() as connection:
                connection.execute(
                    "INSERT INTO runs(id,source_id,started_at) VALUES (?,?,?)",
                    (run_id, source_id, started_at),
                )

        await asyncio.to_thread(operation)

    async def finish_run(self, run_id: str, documents: int, opportunities: int, errors: list[str]) -> None:
        def operation() -> None:
            with self._connect() as connection:
                connection.execute(
                    """UPDATE runs SET completed_at=?,documents_processed=?,
                    opportunities_found=?,errors_json=? WHERE id=?""",
                    (datetime.now(timezone.utc).isoformat(), documents, opportunities, json.dumps(errors), run_id),
                )

        await asyncio.to_thread(operation)

    async def list_opportunities(
        self, limit: int = 100, jurisdiction: str | None = None, signal_type: str | None = None
    ) -> list[dict[str, Any]]:
        def operation() -> list[dict[str, Any]]:
            clauses: list[str] = []
            values: list[Any] = []
            if jurisdiction:
                clauses.append("jurisdiction = ?")
                values.append(jurisdiction)
            if signal_type:
                clauses.append("signal_type = ?")
                values.append(signal_type)
            where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
            values.append(limit)
            with self._connect() as connection:
                rows = connection.execute(
                    f"SELECT payload_json FROM opportunities{where} ORDER BY updated_at DESC LIMIT ?",
                    values,
                ).fetchall()
                return [json.loads(row["payload_json"]) for row in rows]

        return await asyncio.to_thread(operation)

    async def list_sources(self) -> list[dict[str, Any]]:
        def operation() -> list[dict[str, Any]]:
            with self._connect() as connection:
                rows = connection.execute("SELECT spec_json FROM sources ORDER BY name").fetchall()
                return [json.loads(row["spec_json"]) for row in rows]

        return await asyncio.to_thread(operation)

    async def list_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        def operation() -> list[dict[str, Any]]:
            with self._connect() as connection:
                rows = connection.execute(
                    "SELECT * FROM runs ORDER BY started_at DESC LIMIT ?", (limit,)
                ).fetchall()
                results = [dict(row) for row in rows]
                for result in results:
                    result["errors"] = json.loads(result.pop("errors_json"))
                return results

        return await asyncio.to_thread(operation)

    async def stats(self) -> dict[str, Any]:
        def operation() -> dict[str, Any]:
            with self._connect() as connection:
                counts = {}
                for table in ("sources", "documents", "opportunities", "runs"):
                    counts[table] = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                counts["by_type"] = {
                    row[0]: row[1]
                    for row in connection.execute(
                        "SELECT signal_type,COUNT(*) FROM opportunities GROUP BY signal_type"
                    ).fetchall()
                }
                return counts

        return await asyncio.to_thread(operation)

