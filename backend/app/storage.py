"""Storage adapters: Supabase (production) and SQLite (local and tests).

Both adapters expose the same async methods and use tables prefixed
`fixmemory_`. The Supabase adapter uses the service role key and is only
called from the backend.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from .config import Settings
from .errors import StorageError

INCIDENTS = "fixmemory_incidents"
ANALYSES = "fixmemory_analyses"
FEEDBACK = "fixmemory_feedback"
MEMORY_EVENTS = "fixmemory_memory_events"
PATTERN_REPORTS = "fixmemory_pattern_reports"
BENCHMARK_RUNS = "fixmemory_benchmark_runs"

JSON_FIELDS: dict[str, list[str]] = {
    INCIDENTS: ["raw"],
    ANALYSES: ["result"],
    FEEDBACK: ["retain_usage"],
    MEMORY_EVENTS: ["metadata"],
    PATTERN_REPORTS: ["report"],
    BENCHMARK_RUNS: ["config", "summary", "results"],
}

BOOL_FIELDS: dict[str, list[str]] = {
    ANALYSES: ["use_memory", "guardrail_triggered"],
    FEEDBACK: ["verified", "hindsight_synced"],
}

SQLITE_SCHEMA = """
create table if not exists fixmemory_incidents (
  id text primary key, created_at text not null, title text not null, description text not null default '',
  error_logs text not null default '', service text not null, language text not null default '',
  framework text not null default '', dependency text not null default '', version text not null default '',
  environment text not null, severity text not null, reporter text not null default '',
  redacted_count integer not null default 0, status text not null default 'open', raw text not null default '{}'
);
create index if not exists fm_incidents_created_idx on fixmemory_incidents (created_at desc);
create table if not exists fixmemory_analyses (
  id text primary key, incident_id text not null, created_at text not null, mode text not null,
  use_memory integer not null default 1, root_cause_category text not null default '', confidence real,
  evidence_count integer not null default 0, guardrail_triggered integer not null default 0,
  model text not null default '', latency_ms integer not null default 0, result text not null default '{}'
);
create index if not exists fm_analyses_incident_idx on fixmemory_analyses (incident_id);
create table if not exists fixmemory_feedback (
  id text primary key, incident_id text not null, analysis_id text, created_at text not null, outcome text not null,
  verified integer not null default 0, applied_fix text not null default '', notes text not null default '',
  developer text not null default '', hindsight_synced integer not null default 0,
  hindsight_document_id text, sync_error text, retain_usage text
);
create index if not exists fm_feedback_incident_idx on fixmemory_feedback (incident_id);
create table if not exists fixmemory_memory_events (
  id text primary key, feedback_id text, incident_id text, created_at text not null, event_type text not null,
  document_id text, content text, metadata text not null default '{}', status text not null, error text
);
create index if not exists fm_memory_events_created_idx on fixmemory_memory_events (created_at desc);
create table if not exists fixmemory_pattern_reports (
  id text primary key, created_at text not null, report text not null default '{}'
);
create table if not exists fixmemory_benchmark_runs (
  id text primary key, created_at text not null, config text not null default '{}',
  summary text not null default '{}', results text not null default '[]'
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _encode(table: str, data: dict[str, Any], *, sqlite: bool) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in data.items():
        if key in JSON_FIELDS.get(table, []):
            if sqlite:
                out[key] = json.dumps(value) if value is not None else None
            else:
                out[key] = value if value is not None else None
        elif isinstance(value, bool):
            out[key] = int(value) if sqlite else value
        else:
            out[key] = value
    return out


def _decode(table: str, row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    for key in JSON_FIELDS.get(table, []):
        value = out.get(key)
        if isinstance(value, str):
            if value == "":
                out[key] = None
            else:
                try:
                    out[key] = json.loads(value)
                except json.JSONDecodeError:
                    out[key] = None
    for key in BOOL_FIELDS.get(table, []):
        if key in out and out[key] is not None:
            out[key] = bool(out[key])
    return out


class SQLiteStorage:
    kind = "sqlite"

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._conn: sqlite3.Connection | None = None
        self._lock = asyncio.Lock()

    def _db(self) -> sqlite3.Connection:
        if self._conn is None:
            raise StorageError("Storage is not initialized.")
        return self._conn

    async def init(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SQLITE_SCHEMA)
        self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    async def _insert(self, table: str, data: dict[str, Any]) -> dict[str, Any]:
        encoded = _encode(table, data, sqlite=True)
        columns = ", ".join(encoded.keys())
        placeholders = ", ".join("?" for _ in encoded)
        async with self._lock:
            db = self._db()
            db.execute(f"insert into {table} ({columns}) values ({placeholders})", list(encoded.values()))
            db.commit()
            row = db.execute(f"select * from {table} where id = ?", (data["id"],)).fetchone()
        if row is None:
            raise StorageError("The record was not saved.")
        return _decode(table, dict(row))

    async def _get(self, table: str, record_id: str) -> dict[str, Any] | None:
        async with self._lock:
            row = self._db().execute(f"select * from {table} where id = ?", (record_id,)).fetchone()
        return _decode(table, dict(row)) if row else None

    async def _list(
        self,
        table: str,
        *,
        limit: int = 50,
        order_desc: bool = True,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        for key, value in (filters or {}).items():
            clauses.append(f"{key} = ?")
            params.append(value)
        where = f" where {' and '.join(clauses)}" if clauses else ""
        direction = "desc" if order_desc else "asc"
        sql = f"select * from {table}{where} order by created_at {direction} limit ?"
        params.append(int(limit))
        async with self._lock:
            rows = self._db().execute(sql, params).fetchall()
        return [_decode(table, dict(row)) for row in rows]

    async def _update(self, table: str, record_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        if not patch:
            return await self._get(table, record_id)
        encoded = _encode(table, patch, sqlite=True)
        assignments = ", ".join(f"{key} = ?" for key in encoded)
        async with self._lock:
            db = self._db()
            db.execute(f"update {table} set {assignments} where id = ?", [*encoded.values(), record_id])
            db.commit()
            row = db.execute(f"select * from {table} where id = ?", (record_id,)).fetchone()
        return _decode(table, dict(row)) if row else None

    async def create_incident(self, data: dict[str, Any]) -> dict[str, Any]:
        return await self._insert(INCIDENTS, data)

    async def get_incident(self, incident_id: str) -> dict[str, Any] | None:
        return await self._get(INCIDENTS, incident_id)

    async def list_incidents(self, limit: int = 20) -> list[dict[str, Any]]:
        return await self._list(INCIDENTS, limit=limit)

    async def create_analysis(self, data: dict[str, Any]) -> dict[str, Any]:
        return await self._insert(ANALYSES, data)

    async def list_analyses(self, incident_id: str, limit: int = 10) -> list[dict[str, Any]]:
        return await self._list(ANALYSES, limit=limit, filters={"incident_id": incident_id})

    async def get_analysis(self, analysis_id: str) -> dict[str, Any] | None:
        return await self._get(ANALYSES, analysis_id)

    async def create_feedback(self, data: dict[str, Any]) -> dict[str, Any]:
        return await self._insert(FEEDBACK, data)

    async def get_feedback(self, feedback_id: str) -> dict[str, Any] | None:
        return await self._get(FEEDBACK, feedback_id)

    async def list_feedback_for_incident(self, incident_id: str, limit: int = 20) -> list[dict[str, Any]]:
        return await self._list(FEEDBACK, limit=limit, filters={"incident_id": incident_id})

    async def list_feedback(self, limit: int = 100) -> list[dict[str, Any]]:
        return await self._list(FEEDBACK, limit=limit)

    async def update_feedback(self, feedback_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        return await self._update(FEEDBACK, feedback_id, patch)

    async def create_memory_event(self, data: dict[str, Any]) -> dict[str, Any]:
        return await self._insert(MEMORY_EVENTS, data)

    async def list_memory_events(self, limit: int = 50) -> list[dict[str, Any]]:
        return await self._list(MEMORY_EVENTS, limit=limit)

    async def memory_stats(self) -> dict[str, Any]:
        feedback = await self.list_feedback(limit=1000)
        events = await self.list_memory_events(limit=1000)
        return {
            "feedback_total": len(feedback),
            "verified_success": sum(1 for f in feedback if f.get("outcome") == "success"),
            "verified_failed": sum(1 for f in feedback if f.get("outcome") == "failed"),
            "partial": sum(1 for f in feedback if f.get("outcome") == "partial"),
            "pending_sync": sum(1 for f in feedback if not f.get("hindsight_synced")),
            "synced": sum(1 for f in feedback if f.get("hindsight_synced")),
            "memory_events_total": len(events),
            "retain_success": sum(1 for e in events if e.get("status") == "synced"),
            "retain_failed": sum(1 for e in events if e.get("status") == "pending"),
        }

    async def save_pattern_report(self, report: dict[str, Any]) -> dict[str, Any]:
        await self._insert(
            PATTERN_REPORTS,
            {"id": report["id"], "created_at": report["created_at"], "report": report},
        )
        return report

    async def get_latest_pattern_report(self) -> dict[str, Any] | None:
        rows = await self._list(PATTERN_REPORTS, limit=1)
        if not rows:
            return None
        report = dict(rows[0].get("report") or {})
        report.setdefault("id", rows[0]["id"])
        report.setdefault("created_at", rows[0]["created_at"])
        return report

    async def save_benchmark_run(self, report: dict[str, Any]) -> dict[str, Any]:
        await self._insert(
            BENCHMARK_RUNS,
            {
                "id": report["id"],
                "created_at": report["created_at"],
                "config": report.get("config") or {},
                "summary": report.get("summary") or {},
                "results": report.get("per_incident") or [],
            },
        )
        return report

    async def get_latest_benchmark_run(self) -> dict[str, Any] | None:
        rows = await self._list(BENCHMARK_RUNS, limit=1)
        if not rows:
            return None
        row = rows[0]
        return {
            "id": row["id"],
            "created_at": row["created_at"],
            "status": "completed",
            "config": row.get("config") or {},
            "summary": row.get("summary") or {},
            "per_incident": row.get("results") or [],
        }

    async def list_benchmark_runs(self, limit: int = 10) -> list[dict[str, Any]]:
        return await self._list(BENCHMARK_RUNS, limit=limit)


class SupabaseStorage:
    kind = "supabase"

    def __init__(self, url: str, service_key: str, user_agent: str = "FixMemoryAI/1.0") -> None:
        self._http = httpx.AsyncClient(
            base_url=url.rstrip("/"),
            headers={
                "apikey": service_key,
                "Authorization": f"Bearer {service_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": user_agent,
            },
            timeout=httpx.Timeout(20.0),
        )

    async def init(self) -> None:
        return None

    async def close(self) -> None:
        await self._http.aclose()

    @staticmethod
    def _fail(action: str, status: int) -> StorageError:
        return StorageError(f"Database {action} failed (HTTP {status}). Try again shortly.")

    async def _insert(self, table: str, data: dict[str, Any]) -> dict[str, Any]:
        encoded = _encode(table, data, sqlite=False)
        try:
            response = await self._http.post(
                f"/rest/v1/{table}",
                json=encoded,
                headers={"Prefer": "return=representation"},
            )
        except httpx.HTTPError as exc:
            raise StorageError("Database is unreachable right now.") from exc
        if response.status_code >= 300:
            raise self._fail("insert", response.status_code)
        try:
            rows = response.json()
        except ValueError as exc:
            raise StorageError("Database returned an invalid response.") from exc
        if not isinstance(rows, list) or not rows:
            return _decode(table, data)
        return _decode(table, rows[0])

    async def _list(
        self,
        table: str,
        *,
        limit: int = 50,
        order_desc: bool = True,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, str] = {
            "select": "*",
            "order": f"created_at.{'desc' if order_desc else 'asc'}",
            "limit": str(int(limit)),
        }
        for key, value in (filters or {}).items():
            params[key] = f"eq.{value}"
        try:
            response = await self._http.get(f"/rest/v1/{table}", params=params)
        except httpx.HTTPError as exc:
            raise StorageError("Database is unreachable right now.") from exc
        if response.status_code >= 300:
            raise self._fail("read", response.status_code)
        try:
            rows = response.json()
        except ValueError as exc:
            raise StorageError("Database returned an invalid response.") from exc
        if not isinstance(rows, list):
            raise StorageError("Database returned an invalid response.")
        return [_decode(table, row) for row in rows if isinstance(row, dict)]

    async def _get(self, table: str, record_id: str) -> dict[str, Any] | None:
        rows = await self._list(table, limit=1, filters={"id": record_id})
        return rows[0] if rows else None

    async def _update(self, table: str, record_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        if not patch:
            return await self._get(table, record_id)
        encoded = _encode(table, patch, sqlite=False)
        try:
            response = await self._http.patch(
                f"/rest/v1/{table}",
                params={"id": f"eq.{record_id}"},
                json=encoded,
                headers={"Prefer": "return=representation"},
            )
        except httpx.HTTPError as exc:
            raise StorageError("Database is unreachable right now.") from exc
        if response.status_code >= 300:
            raise self._fail("update", response.status_code)
        try:
            rows = response.json()
        except ValueError as exc:
            raise StorageError("Database returned an invalid response.") from exc
        if isinstance(rows, list) and rows:
            return _decode(table, rows[0])
        return await self._get(table, record_id)

    async def create_incident(self, data: dict[str, Any]) -> dict[str, Any]:
        return await self._insert(INCIDENTS, data)

    async def get_incident(self, incident_id: str) -> dict[str, Any] | None:
        return await self._get(INCIDENTS, incident_id)

    async def list_incidents(self, limit: int = 20) -> list[dict[str, Any]]:
        return await self._list(INCIDENTS, limit=limit)

    async def create_analysis(self, data: dict[str, Any]) -> dict[str, Any]:
        return await self._insert(ANALYSES, data)

    async def list_analyses(self, incident_id: str, limit: int = 10) -> list[dict[str, Any]]:
        return await self._list(ANALYSES, limit=limit, filters={"incident_id": incident_id})

    async def get_analysis(self, analysis_id: str) -> dict[str, Any] | None:
        return await self._get(ANALYSES, analysis_id)

    async def create_feedback(self, data: dict[str, Any]) -> dict[str, Any]:
        return await self._insert(FEEDBACK, data)

    async def get_feedback(self, feedback_id: str) -> dict[str, Any] | None:
        return await self._get(FEEDBACK, feedback_id)

    async def list_feedback_for_incident(self, incident_id: str, limit: int = 20) -> list[dict[str, Any]]:
        return await self._list(FEEDBACK, limit=limit, filters={"incident_id": incident_id})

    async def list_feedback(self, limit: int = 100) -> list[dict[str, Any]]:
        return await self._list(FEEDBACK, limit=limit)

    async def update_feedback(self, feedback_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        return await self._update(FEEDBACK, feedback_id, patch)

    async def create_memory_event(self, data: dict[str, Any]) -> dict[str, Any]:
        return await self._insert(MEMORY_EVENTS, data)

    async def list_memory_events(self, limit: int = 50) -> list[dict[str, Any]]:
        return await self._list(MEMORY_EVENTS, limit=limit)

    async def memory_stats(self) -> dict[str, Any]:
        feedback = await self.list_feedback(limit=1000)
        events = await self.list_memory_events(limit=1000)
        return {
            "feedback_total": len(feedback),
            "verified_success": sum(1 for f in feedback if f.get("outcome") == "success"),
            "verified_failed": sum(1 for f in feedback if f.get("outcome") == "failed"),
            "partial": sum(1 for f in feedback if f.get("outcome") == "partial"),
            "pending_sync": sum(1 for f in feedback if not f.get("hindsight_synced")),
            "synced": sum(1 for f in feedback if f.get("hindsight_synced")),
            "memory_events_total": len(events),
            "retain_success": sum(1 for e in events if e.get("status") == "synced"),
            "retain_failed": sum(1 for e in events if e.get("status") == "pending"),
        }

    async def save_pattern_report(self, report: dict[str, Any]) -> dict[str, Any]:
        await self._insert(
            PATTERN_REPORTS,
            {"id": report["id"], "created_at": report["created_at"], "report": report},
        )
        return report

    async def get_latest_pattern_report(self) -> dict[str, Any] | None:
        rows = await self._list(PATTERN_REPORTS, limit=1)
        if not rows:
            return None
        report = dict(rows[0].get("report") or {})
        report.setdefault("id", rows[0]["id"])
        report.setdefault("created_at", rows[0]["created_at"])
        return report

    async def save_benchmark_run(self, report: dict[str, Any]) -> dict[str, Any]:
        await self._insert(
            BENCHMARK_RUNS,
            {
                "id": report["id"],
                "created_at": report["created_at"],
                "config": report.get("config") or {},
                "summary": report.get("summary") or {},
                "results": report.get("per_incident") or [],
            },
        )
        return report

    async def get_latest_benchmark_run(self) -> dict[str, Any] | None:
        rows = await self._list(BENCHMARK_RUNS, limit=1)
        if not rows:
            return None
        row = rows[0]
        return {
            "id": row["id"],
            "created_at": row["created_at"],
            "status": "completed",
            "config": row.get("config") or {},
            "summary": row.get("summary") or {},
            "per_incident": row.get("results") or [],
        }

    async def list_benchmark_runs(self, limit: int = 10) -> list[dict[str, Any]]:
        return await self._list(BENCHMARK_RUNS, limit=limit)


StorageType = SQLiteStorage | SupabaseStorage


def make_storage(settings: Settings) -> StorageType:
    if settings.storage_kind == "supabase":
        return SupabaseStorage(settings.supabase_url, settings.supabase_service_key, settings.user_agent)
    return SQLiteStorage(settings.sqlite_file)
