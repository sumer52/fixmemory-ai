"""HTTP routes for FixMemory AI. Routes stay thin; logic lives in services.

Every route has an OpenAPI summary, description and tag so /docs is a complete
API reference. All responses are JSON objects. Errors always use the shape
{"error": {"code": str, "message": str, "details": list}}.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Query, Request

from ..errors import AppError
from ..models import (
    AnalyzeRequest,
    BenchmarkRequest,
    FeedbackInput,
    PatternRequest,
    RecallRequest,
    SeedRequest,
)
from ..storage import now_iso

router = APIRouter(prefix="/api")

ERROR_DOCS: dict[int | str, dict[str, Any]] = {
    400: {"description": "Bad request or missing prerequisite data (error envelope)."},
    404: {"description": "Resource not found (error envelope)."},
    413: {"description": "Request body is larger than 1 MB (error envelope)."},
    422: {"description": "Input validation failed. error.details lists field messages."},
    429: {"description": "Rate limit reached (error envelope with Retry-After header)."},
    500: {"description": "Unexpected server error. No stack trace or upstream body is returned."},
    502: {"description": "Upstream Hindsight or Groq error with a safe message."},
    503: {"description": "A required service is not configured (missing server key)."},
    504: {"description": "Upstream timeout or unfinished memory operation."},
}


@router.get(
    "/health",
    tags=["System"],
    summary="Health check",
    description=(
        "Returns service status, version and which integrations are configured. "
        "Exposes booleans only, never key values. This route is not rate limited."
    ),
    responses={200: {"description": "Service is up. Shows hindsight, groq and storage status."}},
)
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


@router.get(
    "/config",
    tags=["System"],
    summary="Public configuration",
    description=(
        "Returns non-secret settings that the dashboard needs: feature flags, bank names, "
        "model name, storage kind and input limits. Never returns API keys."
    ),
    responses={200: {"description": "Public configuration without secrets."}},
)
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


@router.post(
    "/incidents/analyze",
    tags=["Incidents"],
    summary="Submit an incident and analyze it",
    description=(
        "Runs the full analysis pipeline:\n"
        "1. Validate the incident (title 3-200 chars, service required, description or logs >= 10 chars, "
        "logs <= 20000 chars).\n"
        "2. Redact secrets and save the incident.\n"
        "3. Recall historical evidence from Hindsight (skipped when use_memory=false or Hindsight is not configured).\n"
        "4. Ask Groq for a structured root cause hypothesis, recommended fix and alternatives.\n"
        "5. Remove citations that are not in the recalled evidence and run the failed-fix guardrail.\n"
        "6. Save the analysis and return the structured result.\n\n"
        "If Hindsight fails, the analysis continues in degraded mode with memory_used=false and a warning. "
        "If Groq fails, the endpoint returns a safe 502/504 error. Secret values never reach storage or upstreams."
    ),
    responses={
        200: {
            "description": (
                "Structured analysis: incident_id, analysis_id, mode, root_cause, recommended_fix, "
                "alternative_fixes, avoided_solutions, cited_memory_ids, version_notes, evidence, "
                "guardrail, warnings, llm usage, timings and redacted_count."
            )
        },
        **ERROR_DOCS,
    },
)
async def analyze_incident(body: AnalyzeRequest, request: Request) -> dict[str, Any]:
    state = request.app.state
    return await state.analysis.analyze(body.incident, use_memory=body.use_memory)


@router.get(
    "/incidents",
    tags=["Incidents"],
    summary="List incident history",
    description=(
        "Returns recent incidents, newest first. The list omits raw descriptions and error logs "
        "to keep responses small. Use the detail route for full data."
    ),
    responses={200: {"description": "items[] with id, created_at, title, service, version, environment, severity, status."}},
)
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


@router.get(
    "/incidents/{incident_id}",
    tags=["Incidents"],
    summary="Get one incident with analyses and feedback",
    description="Returns the stored incident (redacted), its analyses (newest first) and developer feedback records.",
    responses={200: {"description": "incident, analyses[] and feedback[]"}, 404: ERROR_DOCS[404]},
)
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


@router.post(
    "/incidents/{incident_id}/feedback",
    status_code=201,
    tags=["Feedback"],
    summary="Submit developer feedback and store a verified memory",
    description=(
        "Stores human-verified feedback for an incident and retains it in Hindsight. "
        "`verified=true` is required because only checked outcomes become memory. "
        "Outcome `failed` also needs notes (>= 5 chars) that explain the failure. "
        "Success feedback is stored as outcome=verified_success. Failed feedback is stored as "
        "outcome=verified_failed so later analyses avoid the same fix. "
        "If Hindsight fails, the feedback is saved with hindsight_synced=false and can be retried."
    ),
    responses={
        201: {"description": "feedback record + memory_event + message. Check hindsight_synced for sync state."},
        **ERROR_DOCS,
    },
)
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


@router.post(
    "/feedback/{feedback_id}/retry",
    tags=["Feedback"],
    summary="Retry a pending memory write",
    description=(
        "Retries the Hindsight Retain call for a saved feedback record. Uses the same document_id, "
        "so a retry is idempotent. Already synced feedback returns without another upstream call."
    ),
    responses={200: {"description": "feedback record + memory_event + message"}, 404: ERROR_DOCS[404]},
)
async def retry_feedback(feedback_id: str, request: Request) -> dict[str, Any]:
    return await request.app.state.memory.sync_feedback(feedback_id)


@router.get(
    "/memory/events",
    tags=["Memory"],
    summary="List memory audit events",
    description="Returns Retain success and failure events (newest first) for the dashboard and debugging.",
    responses={200: {"description": "items[] with event_type, status, document_id, error and timestamps."}},
)
async def memory_events(request: Request, limit: int = Query(default=50, ge=1, le=200)) -> dict[str, Any]:
    rows = await request.app.state.storage.list_memory_events(limit=limit)
    return {"items": rows, "count": len(rows)}


@router.get(
    "/memory/stats",
    tags=["Memory"],
    summary="Memory statistics",
    description="Counts verified success, failed and partial feedback, sync state, and Retain event totals.",
    responses={200: {"description": "Counts plus configured bank IDs and storage backend."}},
)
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


@router.post(
    "/memory/recall",
    tags=["Memory"],
    summary="Retrieve historical incident evidence",
    description=(
        "Searches the Hindsight bank and returns ranked historical incident evidence with outcome "
        "(verified_success, verified_failed, partial, unverified) and compatibility against the optional "
        "service, version and environment. Works without calling Groq. Returns 503 when Hindsight is not configured."
    ),
    responses={
        200: {"description": "items[] (ranked evidence), count, raw_count, context, bank_id, latency_ms, warnings."},
        **ERROR_DOCS,
    },
)
async def recall_memory(body: RecallRequest, request: Request) -> dict[str, Any]:
    return await request.app.state.memory.recall_history(
        body.query,
        service=body.service,
        version=body.version,
        environment=body.environment or "",
        limit=body.limit,
        budget=body.budget,
    )


@router.post(
    "/memory/seed",
    tags=["Memory"],
    summary="Seed synthetic history into the demo bank",
    description=(
        "Retains the generated synthetic history incidents (up to limit) into the demo bank. "
        "Idempotent by document_id. Needs Hindsight; no Groq call is made."
    ),
    responses={200: {"description": "seeded, chunks, bank_id, usage, document_ids, event_id"}, **ERROR_DOCS},
)
async def seed_memory(body: SeedRequest, request: Request) -> dict[str, Any]:
    state = request.app.state
    history = state.datasets.history()
    if not history:
        raise AppError("dataset_missing", "History dataset is missing. Run scripts/generate_incidents.py first.", 400)
    entries = history[: body.limit]
    return await state.memory.seed_history(entries, state.settings.hindsight_bank_id, event_type="demo_seed")


@router.post(
    "/patterns/reflect",
    tags=["Patterns"],
    summary="Find recurring patterns with Hindsight Reflect",
    description=(
        "Calls Hindsight Reflect over the demo bank with a JSON schema. Returns structured recurring patterns, "
        "lessons, risky fixes, source memories, usage and warnings. The report is saved as the latest report. "
        "Returns 503 when Hindsight is not configured."
    ),
    responses={200: {"description": "Saved pattern report including sources[] and structured_output_available."}, **ERROR_DOCS},
)
async def reflect_patterns(body: PatternRequest, request: Request) -> dict[str, Any]:
    return await request.app.state.patterns.reflect(body.focus)


@router.get(
    "/patterns/latest",
    tags=["Patterns"],
    summary="Get the latest pattern report",
    description="Returns the most recent saved Reflect report, or status=none when no report exists yet.",
    responses={200: {"description": "report (or null) and status (ok | none)."}},
)
async def latest_patterns(request: Request) -> dict[str, Any]:
    report = await request.app.state.storage.get_latest_pattern_report()
    return {"report": report, "status": "ok" if report else "none"}


@router.post(
    "/benchmark/run",
    tags=["Benchmark"],
    summary="Run the with/without memory comparison",
    description=(
        "Memory comparison benchmark. Seeds the 80 synthetic history incidents into the benchmark bank, "
        "then analyzes the held-out evaluation incidents twice with the same model and prompt: "
        "with Hindsight memory and without memory. Scores root-cause match, fix relevance, quality, "
        "forbidden-fix avoidance, grounded citations, guardrail triggers, latency and tokens. "
        "Saves the report to storage and data/benchmark_results.json. Needs both Hindsight and Groq; returns 503 otherwise."
    ),
    responses={200: {"description": "Completed benchmark report with summary.with_hindsight, summary.without_hindsight and delta."}, **ERROR_DOCS},
)
async def run_benchmark(body: BenchmarkRequest, request: Request) -> dict[str, Any]:
    return await request.app.state.benchmark.run(limit=body.limit)


@router.get(
    "/benchmark/latest",
    tags=["Benchmark"],
    summary="Get the latest memory comparison report",
    description=(
        "Returns the latest saved benchmark run from storage, or falls back to data/benchmark_results.json. "
        "Returns status=not_run and report=null when no real run exists. It never invents numbers."
    ),
    responses={200: {"description": "report (or null) and status (completed | not_run)."}},
)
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


@router.get(
    "/benchmark/datasets",
    tags=["Benchmark"],
    summary="Dataset summary",
    description="Counts for the synthetic history dataset and the held-out evaluation dataset, plus overlap checks.",
    responses={200: {"description": "history and evaluation dataset metadata."}},
)
async def benchmark_datasets(request: Request) -> dict[str, Any]:
    return request.app.state.datasets.summary()


@router.get(
    "/demo/samples",
    tags=["Demo"],
    summary="Demo incidents",
    description="Returns sample evaluation incidents (with ground truth removed) for the dashboard Analyze form.",
    responses={200: {"description": "items[] of sample incidents and count."}},
)
async def demo_samples(request: Request, limit: int = Query(default=6, ge=1, le=12)) -> dict[str, Any]:
    items = request.app.state.datasets.samples(limit=limit)
    return {"items": items, "count": len(items)}
