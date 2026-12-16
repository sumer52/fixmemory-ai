# FixMemory AI — API Reference

Base URL (local): `http://127.0.0.1:8010`
Interactive docs: `GET /docs` (Swagger UI) and `GET /openapi.json` (OpenAPI 3 schema)
Health check: `GET /api/health`

The backend is a FastAPI app that uses three integrations:

| Integration | Used for | Missing key behaviour |
| --- | --- | --- |
| Groq (`GROQ_API_KEY`) | Incident analysis (root cause, recommended fix, alternatives) | Analysis, benchmark and Reflect return a safe error or degraded result |
| Hindsight Cloud (`HINDSIGHT_API_KEY`) | Historical recall, verified resolution storage, failed-fix tracking, Reflect patterns | Analysis runs in degraded mode (`memory_used=false`); recall/search returns `503` |
| Supabase (`SUPABASE_URL`, `SUPABASE_SERVICE_KEY`) | Stores incidents, analyses, feedback, memory events, pattern reports, benchmark runs | Falls back to local SQLite when Supabase env vars are empty |

No API key is ever returned by any endpoint. Incident text is redacted before it is stored or sent to Groq/Hindsight.

## Response format

- Success responses are JSON objects (status `200` or `201`).
- Error responses always use this shape:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Human-readable safe message.",
    "details": [{"field": "incident.title", "message": "String should have at least 3 characters"}]
  }
}
```

Error codes: `validation_error` (422), `not_found` (404), `not_configured` (503), `hindsight_error` (502/504), `llm_error` (502/504), `storage_error` (503), `rate_limited` (429), `payload_too_large` (413), `dataset_missing` (400), `internal_error` (500).

Upstream error bodies, stack traces and API keys are never included in responses.

## Global behaviour

- Security headers on every response: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`.
- Request body limit: 1 MB (HTTP 413 above that).
- Rate limit: `RATE_LIMIT_PER_MINUTE` requests per client IP per minute. `/api/health` is not limited. HTTP 429 includes `Retry-After: 30`.
- CORS: configured origins from `CORS_ORIGINS` plus Vercel preview origins when `ALLOW_VERCEL_PREVIEWS=true`.
- Every `/api/*` response includes `X-Response-Time-Ms`.

## Input validation

| Model | Rules |
| --- | --- |
| `IncidentInput` | `title` 3–200 chars; `service` required (1–100); `description` ≤ 4000; `error_logs` ≤ 20000; description or logs must total ≥ 10 chars; `environment` in production/staging/development/testing/other; `severity` in critical/high/medium/low; `version`, `language`, `framework`, `dependency`, `reporter` have length limits |
| `AnalyzeRequest` | `incident` required; `use_memory` boolean, default `true` |
| `FeedbackInput` | `outcome` in success/failed/partial; `verified` must be `true`; `notes` ≥ 5 chars when `outcome=failed`; `applied_fix` ≤ 4000; `notes` ≤ 2000 |
| `RecallRequest` | `query` 2–2000 chars; `limit` 1–20; optional `service`, `version`, `environment`; optional `budget` low/mid/high |
| `PatternRequest` | `focus` ≤ 500 chars |
| `SeedRequest` | `limit` 1–100 |
| `BenchmarkRequest` | `limit` 1–50 |

Query parameters: `limit` is validated on list routes (`/api/incidents` 1–100, `/api/memory/events` 1–200, `/api/demo/samples` 1–12).

## Endpoints

### System

#### `GET /api/health`
Returns `status`, `service`, `version`, `time`, `hindsight.configured`, `groq.configured`, `storage.backend`.

#### `GET /api/config`
Returns public settings: app name/version/environment, configured flags, bank IDs, Groq model, storage backend and limits.

### Incidents

#### `POST /api/incidents/analyze`
Request:

```json
{
  "incident": {
    "title": "Checkout API Postgres pool timeouts",
    "description": "Checkout requests time out after a deploy.",
    "error_logs": "Error: timeout exceeded when trying to connect",
    "service": "payments-api",
    "language": "JavaScript",
    "framework": "Express",
    "dependency": "pg",
    "version": "18.17.0",
    "environment": "production",
    "severity": "critical",
    "reporter": "on-call"
  },
  "use_memory": true
}
```

Pipeline: validate → redact secrets → save incident → Hindsight Recall → rank evidence (outcome + version/environment compatibility) → Groq JSON analysis → remove unknown citations → deterministic failed-fix guardrail → save analysis.

Response fields:
- `incident_id`, `analysis_id`, `created_at`
- `mode`: `with_hindsight` | `without_hindsight` | `hindsight_no_match` | `hindsight_unavailable`
- `use_memory`, `memory_used`
- `root_cause`: `{summary, category, confidence, reasoning}` (the root cause hypothesis)
- `recommended_fix`: `{title, summary, steps[], commands[], verification[]}` or `null` when withheld by the guardrail
- `alternative_fixes[]`, `avoided_solutions[]` (failed fixes not recommended, with reason)
- `cited_memory_ids[]` (only IDs present in `evidence`)
- `version_notes`
- `evidence[]`: `id`, `text`, `type`, `context`, `metadata`, `tags`, `mentioned_at`, `document_id`, `score`, `scores`, `outcome`, `compatibility`, `relevance_reason`, `service`, `memory_version`, `memory_environment`, `root_cause`, `solution_title`, `solution_summary`, `solution_steps`, `failure_notes`, `lesson`
- `guardrail`: `{triggered, blocked[], withheld, notes}`
- `warnings[]`, `llm {model, usage, latency_ms}`, `timings {recall_ms, llm_ms, total_ms}`, `redacted_count`, `analyzed_incident`

Notes:
- If Hindsight is not configured or Recall fails, the request still succeeds with `mode=hindsight_unavailable`, `memory_used=false`, empty evidence and a warning.
- If Groq fails (401/429/5xx/timeout/invalid JSON twice), the API returns a safe `502`/`504` error with `code=llm_error`.

#### `GET /api/incidents?limit=20`
Lists recent incidents (newest first, `limit` 1–100). Items omit `description` and `error_logs`.

#### `GET /api/incidents/{incident_id}`
Returns `{incident, analyses[], feedback[]}`. `404` when missing.

### Feedback

#### `POST /api/incidents/{incident_id}/feedback` (201)
Request:

```json
{
  "outcome": "success",
  "verified": true,
  "applied_fix": "Released the client in finally and set idleTimeoutMillis to 10000.",
  "notes": "Pool waiting count stayed at 0.",
  "developer": "On-call SRE"
}
```

- `outcome=success` → Hindsight Retain item with metadata `outcome=verified_success`.
- `outcome=failed` → `outcome=verified_failed` plus `failure_notes`; later analyses block the same fix for the same environment and major version.
- `outcome=partial` → `outcome=partial`.
- Document ID: `fixmemory-feedback-{feedback_id}` (idempotent).
- If Retain fails, the feedback is saved with `hindsight_synced=false` and `sync_error`, and a `retain_failed` pending memory event is written. HTTP status is still 201.

Response: `{feedback, memory_event, message}`.

#### `POST /api/feedback/{feedback_id}/retry`
Retries the Retain call for a pending feedback record. Reuses the same `document_id`, so retries are idempotent. Already-synced feedback returns without an upstream call.

### Memory

#### `POST /api/memory/recall`
Retrieves historical incident evidence directly from Hindsight without calling Groq.

Request:

```json
{
  "query": "payments-api database connection timeouts after deploy",
  "service": "payments-api",
  "version": "18.17.0",
  "environment": "production",
  "limit": 8,
  "budget": "mid"
}
```

Response: `{query, context, bank_id, items[], count, raw_count, latency_ms, warnings[]}`. Items use the same evidence shape as analyze (ranked; records for the requested service first). `503` when Hindsight is not configured, `502` on upstream failure.

#### `GET /api/memory/stats`
Counts: `feedback_total`, `verified_success`, `verified_failed`, `partial`, `pending_sync`, `synced`, `memory_events_total`, `retain_success`, `retain_failed`, plus `hindsight_configured`, bank IDs and `storage_backend`.

#### `GET /api/memory/events?limit=50`
Retain audit events (`retain_success` / `retain_failed`), newest first, `limit` 1–200.

#### `POST /api/memory/seed`
Seeds synthetic history incidents into the demo bank. Request `{"limit": 80}` (1–100). Idempotent by `fixmemory-history-{id}` document IDs. Response: `{seeded, chunks, bank_id, usage, document_ids[], event_id}`. `503` without Hindsight, `400` when dataset files are missing.

### Patterns

#### `POST /api/patterns/reflect`
Request `{"focus": "database pool incidents"}` (optional, ≤ 500 chars). Calls Hindsight Reflect with a JSON schema. Response: `{id, created_at, focus, bank_id, summary, recurring_patterns[], lessons[], risky_fixes[], text, sources[], usage, latency_ms, structured_output_available, structured_output_error, warnings[]}`. Saved as the latest report. `503` without Hindsight.

#### `GET /api/patterns/latest`
Returns `{report, status}` where `status` is `ok` or `none`.

### Benchmark (memory comparison)

#### `POST /api/benchmark/run`
Request `{"limit": 12}` (1–50, defaults to `BENCHMARK_EVAL_LIMIT`). Seeds 80 synthetic history incidents into the benchmark bank, then analyzes each held-out evaluation incident with the same model and prompt twice: with Hindsight and without Hindsight. Response: completed report with `summary.with_hindsight`, `summary.without_hindsight`, `summary.delta`, `summary.limits[]` and `per_incident[]`. Saved to storage and `data/benchmark_results.json`. `503` if Hindsight or Groq is not configured (no numbers are written).

#### `GET /api/benchmark/latest`
Returns `{report, status}` from storage, else `data/benchmark_results.json`. `status` is `completed` or `not_run`.

#### `GET /api/benchmark/datasets`
Dataset counts and metadata for `data/synthetic_incidents.json` (history) and `data/evaluation_incidents.json` (held-out evaluation).

### Demo

#### `GET /api/demo/samples?limit=6`
Returns sample evaluation incidents (ground truth removed) for the dashboard form. `limit` 1–12.

## Running the backend locally

```bash
cd backend
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt   # Windows
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

Tests (no live keys): `python -m pytest -m "not live" -q`
Tests (real services, keys in `backend/.env`): `python -m pytest -m live -q`
