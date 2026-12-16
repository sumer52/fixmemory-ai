"""HTTP routes for FixMemory AI. Routes stay thin; logic lives in services."""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Query, Request

from ..errors import AppError
from ..models import AnalyzeRequest, BenchmarkRequest, FeedbackInput, PatternRequest, SeedRequest
from ..storage import now_iso

router = APIRouter(prefix="/api")


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "time": now_iso(),
        "hindsight": {"configured": settings.hindsight_configured},
        "groq": {"configured": settings.groq_configured},
        "storage": {"backend": settings.storage_kind},
    }


@router.get("/config")
async def public_config(request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    return {
        "app_name": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "hindsight_configured": settings.hindsight_configured,
        "hindsight_bank_id": settings.hindsight_bank_id,
        "bench_bank_id": settings.bench_bank_id,
        "groq_configured": settings.groq_configured,
        "groq_model": settings.groq_model,
        "storage_backend": settings.storage_kind,
        "max_log_chars": settings.max_log_chars,
        "max_description_chars": settings.max_description_chars,
        "rate_limit_per_minute": settings.rate_limit_per_minute,
    }


@router.post("/incidents/analyze")
async def analyze_incident(body: AnalyzeRequest, request: Request) -> dict[str, Any]:
    state = request.app.state
    return await state.analysis.analyze(body.incident, use_memory=body.use_memory)


@router.get("/incidents")
async def list_incidents(request: Request, limit: int = Query(default=20, ge=1, le=100)) -> dict[str, Any]:
    rows = await request.app.state.storage.list_incidents(limit=limit)
    items = [
        {
            "id": row["id"],
            "created_at": row.get("created_at"),
            "title": row.get("title", ""),
            "service": row.get("service", ""),
            "language": row.get("language", ""),
            "framework": row.get("framework", ""),
            "version": row.get("version", ""),
            "environment": row.get("environment", ""),
            "severity": row.get("severity", ""),
            "status": row.get("status", "open"),
            "redacted_count": row.get("redacted_count", 0),
        }
        for row in rows
    ]
    return {"items": items, "count": len(items)}


@router.get("/incidents/{incident_id}")
async def get_incident(incident_id: str, request: Request) -> dict[str, Any]:
    state = request.app.state
    incident = await state.storage.get_incident(incident_id)
    if not incident:
        raise AppError("not_found", "Incident was not found.", 404)
    analyses = await state.storage.list_analyses(incident_id)
    feedback = await state.storage.list_feedback_for_incident(incident_id)
    formatted = [
        {"id": item["id"], "created_at": item.get("created_at"), "result": item.get("result") or {}}
        for item in analyses
    ]
    return {"incident": incident, "analyses": formatted, "feedback": feedback}


@router.post("/incidents/{incident_id}/feedback", status_code=201)
async def submit_feedback(incident_id: str, body: FeedbackInput, request: Request) -> dict[str, Any]:
    state = request.app.state
    incident = await state.storage.get_incident(incident_id)
    if not incident:
        raise AppError("not_found", "Incident was not found.", 404)
    analyses = await state.storage.list_analyses(incident_id, limit=1)
    analysis_id = analyses[0]["id"] if analyses else None
    feedback_id = str(uuid4())
    created_at = now_iso()
    await state.storage.create_feedback(
        {
            "id": feedback_id,
            "incident_id": incident_id,
            "analysis_id": analysis_id,
            "created_at": created_at,
            "outcome": body.outcome,
            "verified": True,
            "applied_fix": body.applied_fix,
            "notes": body.notes,
            "developer": body.developer,
            "hindsight_synced": False,
            "hindsight_document_id": f"fixmemory-feedback-{feedback_id}",
            "sync_error": None,
            "retain_usage": None,
        }
    )
    return await state.memory.sync_feedback(feedback_id)


@router.post("/feedback/{feedback_id}/retry")
async def retry_feedback(feedback_id: str, request: Request) -> dict[str, Any]:
    return await request.app.state.memory.sync_feedback(feedback_id)


@router.get("/memory/events")
async def memory_events(request: Request, limit: int = Query(default=50, ge=1, le=200)) -> dict[str, Any]:
    rows = await request.app.state.storage.list_memory_events(limit=limit)
    return {"items": rows, "count": len(rows)}


@router.get("/memory/stats")
async def memory_stats(request: Request) -> dict[str, Any]:
    state = request.app.state
    settings = state.settings
    stats = await state.storage.memory_stats()
    return {
        **stats,
        "hindsight_configured": settings.hindsight_configured,
        "hindsight_bank_id": settings.hindsight_bank_id,
        "bench_bank_id": settings.bench_bank_id,
        "storage_backend": settings.storage_kind,
    }


@router.post("/memory/seed")
async def seed_memory(body: SeedRequest, request: Request) -> dict[str, Any]:
    state = request.app.state
    history = state.datasets.history()
    if not history:
        raise AppError("dataset_missing", "History dataset is missing. Run scripts/generate_incidents.py first.", 400)
    entries = history[: body.limit]
    return await state.memory.seed_history(entries, state.settings.hindsight_bank_id, event_type="demo_seed")


@router.post("/patterns/reflect")
async def reflect_patterns(body: PatternRequest, request: Request) -> dict[str, Any]:
    return await request.app.state.patterns.reflect(body.focus)


@router.get("/patterns/latest")
async def latest_patterns(request: Request) -> dict[str, Any]:
    report = await request.app.state.storage.get_latest_pattern_report()
    return {"report": report, "status": "ok" if report else "none"}


@router.post("/benchmark/run")
async def run_benchmark(body: BenchmarkRequest, request: Request) -> dict[str, Any]:
    return await request.app.state.benchmark.run(limit=body.limit)


@router.get("/benchmark/latest")
async def latest_benchmark(request: Request) -> dict[str, Any]:
    state = request.app.state
    report = await state.storage.get_latest_benchmark_run()
    if report is None:
        path = state.settings.data_path / "benchmark_results.json"
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                data = None
            if isinstance(data, dict) and data.get("status") == "completed":
                report = data
    return {"report": report, "status": "completed" if report else "not_run"}


@router.get("/benchmark/datasets")
async def benchmark_datasets(request: Request) -> dict[str, Any]:
    return request.app.state.datasets.summary()


@router.get("/demo/samples")
async def demo_samples(request: Request, limit: int = Query(default=6, ge=1, le=12)) -> dict[str, Any]:
    items = request.app.state.datasets.samples(limit=limit)
    return {"items": items, "count": len(items)}
