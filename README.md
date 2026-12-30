# FixMemory AI

An incident-response assistant that recalls team experience and recommends fixes based on relevant, human-verified operational evidence.

[Project case study](https://sumer-ai-engineering-lab.vercel.app/projects/fixmemory/) · [Developer portfolio](https://sumer-ai-engineering-lab.vercel.app/)

## Project snapshot

| Area | Overview |
| --- | --- |
| **Engineering focus** | Contextual memory retrieval, Groq-assisted reasoning, deterministic failed-fix guardrails, feedback gating, redaction and controlled benchmarking. |
| **Technology stack** | React, FastAPI, Hindsight, Groq, Supabase, GitHub. |
| **Current scope** | Incident-response prototype with human verification; does not execute fixes or claim autonomous remediation. |

**Explore the repository:** [Architecture](ARCHITECTURE.md) · [Backend](backend/) · [Frontend](frontend/) · [Recorded test evidence](TEST_REPORT.md) · [Final audit](FINAL_AUDIT.md)

> Documentation and source manifest review only. Existing test results and deployment links are historical evidence; no new runtime verification or production promotion is implied.


**Incident response with memory that learns only from human-verified fixes.**

FixMemory AI is a self-improving incident response agent for HackWithHyderabad 4.0. It recalls past incidents from **Hindsight Cloud**, cites every memory it uses, blocks fixes that already failed in the same environment and software version, stores verified outcomes back into Hindsight, and measures the difference with a controlled benchmark.

- **Repository:** https://github.com/sumer52/fixmemory-ai
- **Live frontend (Render):** https://fixmemory-ai-web.onrender.com
- **Live API (Render):** https://fixmemory-ai-api.onrender.com · `/api/health` · `/docs`

## The loop

1. **Recall** — the incident (title, description, stack, environment, version, logs) is sent to Hindsight recall.
2. **Rank and select** — recalled memories become evidence cards with an outcome (`verified_success`, `verified_failed`, `partial`, `unverified`) and a compatibility label (`exact`, `compatible`, `mismatch`, `unknown`). Applicable verified-failed memories are always kept so the guardrail can see them.
3. **Reason** — Groq `openai/gpt-oss-120b` receives the incident plus the recalled evidence in JSON mode and must cite memory IDs.
4. **Guardrail** — deterministic code blocks any candidate fix that repeats an exactly-matching verified-failed fix. It removes the fix, promotes an alternative, or withholds the recommendation.
5. **Human verification** — the analyst confirms the real outcome. Feedback without `verified=true` is rejected (HTTP 422). Failed outcomes need a note.
6. **Retain** — the verified record is saved in Supabase first and stored in Hindsight with a stable `document_id` (`fixmemory-feedback-{id}`). If Hindsight fails, the record stays pending and can be retried idempotently.
7. **Reflect** — Hindsight Reflect finds recurring patterns, lessons and risky fixes across all stored memories.

A second request for a similar incident recalls the newly stored memory. This was verified live: feedback on a checkout-api incident was recalled as exact evidence in a separate HTTP request (`docs/evidence/live-e2e-20261216.txt`).

## Why Hindsight

| Need | Hindsight feature | Where |
| --- | --- | --- |
| Find relevant past incidents | Recall (`POST .../memories/recall`) | Every analysis with memory on |
| Store verified learning | Retain (`POST .../memories`, `async:false`) | Feedback endpoint, history seeding |
| Find recurring patterns | Reflect (`POST .../reflect`, structured output) | Patterns view |
| Protect evaluation | Separate banks | `fixmemory-ai`, `fixmemory-ai-bench`, `fixmemory-ai-test` |

Full details, payloads, metadata schema, ranking rules and real memory IDs: [`docs/HINDSIGHT_INTEGRATION.md`](docs/HINDSIGHT_INTEGRATION.md).

## Architecture

```mermaid
flowchart LR
    U[Engineer] --> FE[React + Vite + Tailwind dashboard]
    FE -->|HTTPS JSON| API[FastAPI backend]
    API --> AN[Analysis service]
    AN --> EV[Evidence builder and ranking]
    AN --> GR[Deterministic guardrail]
    API --> MEM[Memory service]
    API --> PAT[Pattern service]
    API --> BEN[Benchmark service]
    EV -->|Recall| HS[(Hindsight Cloud)]
    MEM -->|Retain| HS
    PAT -->|Reflect| HS
    BEN -->|Recall from benchmark bank| HS
    AN -->|JSON mode| GQ[Groq openai/gpt-oss-120b]
    BEN --> GQ
    API --> DB[(Supabase Postgres REST)]
    API -.-> SQ[(SQLite fallback)]
    H[80 synthetic history incidents] -->|seed only| HS
    E[20 held-out evaluation incidents] -->|never seeded| BEN
```

More: [`ARCHITECTURE.md`](ARCHITECTURE.md), [`docs/architecture.mmd`](docs/architecture.mmd).

**Stack:** React 18, Vite 5, Tailwind CSS 3 · FastAPI, Pydantic v2, httpx · Hindsight Cloud · Groq · Supabase (PostgREST) with SQLite fallback · pytest + GitHub Actions · Render + Vercel.

## Repository layout

```
backend/            FastAPI app, services, tests (unit, API, live)
  app/services/     hindsight, llm (Groq), evidence, guardrail, analysis, memory, patterns, scoring, benchmark
  tests/            mocked upstream tests + tests/live real contract tests
frontend/           React + Vite + Tailwind dashboard (Analyze, Incidents, Memory, Patterns, Benchmark)
data/               synthetic_incidents.json (history, seeded) and evaluation_incidents.json (held out)
scripts/            generate_incidents.py, run_benchmark.py, live_e2e_check.py, smoke_live.py
docs/               HINDSIGHT_INTEGRATION, BENCHMARK, DEMO_SCRIPT, PRESENTATION_OUTLINE, evidence/, ...
supabase/           migrations/0001_init.sql (fixmemory_* tables, indexes, RLS)
render.yaml         Render Blueprint for the API
frontend/vercel.json  Vercel config (root directory: frontend)
.github/workflows/ci.yml  backend tests, frontend build, secret scan
```

## Quick start (local)

Requirements: Python 3.12+ (tested on 3.13), Node 20+.

### Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env               # then fill the keys; never commit .env
python -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

Open http://127.0.0.1:8010/api/health and http://127.0.0.1:8010/docs.

### Frontend

```bash
cd frontend
npm install
# frontend/.env.local: VITE_API_BASE_URL=http://127.0.0.1:8010
npm run dev        # http://127.0.0.1:5180
```

Port 8000/5173 may be busy on some machines; the Vite config uses fixed ports 5180 (dev) and 4180 (preview). Change them in `frontend/vite.config.js` and add the origin to `CORS_ORIGINS` if needed.

### Data and memory

```bash
python scripts/generate_incidents.py     # writes data/*.json and validates schema + disjoint IDs
python scripts/run_benchmark.py          # real with/without Hindsight benchmark (needs keys)
python scripts/live_e2e_check.py http://127.0.0.1:8010   # live learning-loop proof
```

In the UI, open **Memory** and click **Seed 80 history incidents** to load the synthetic history into `fixmemory-ai`. Seeding is idempotent by `document_id`. The 20 evaluation incidents are never seeded.

### Environment variables (backend)

All values belong in `backend/.env` locally or in Render's environment settings. Never commit them.

| Variable | Required | Notes |
| --- | --- | --- |
| `HINDSIGHT_API_KEY` | yes for memory | `hsk_...` key from Hindsight Cloud |
| `GROQ_API_KEY` | yes for analysis | `gsk_...` key from Groq |
| `HINDSIGHT_BANK_ID` | no | default `fixmemory-ai` |
| `HINDSIGHT_BENCH_BANK_ID` | no | default `{bank}-bench` |
| `HINDSIGHT_TEST_BANK_ID` | no | default `fixmemory-ai-test` |
| `GROQ_MODEL` | no | default `openai/gpt-oss-120b` |
| `SUPABASE_URL` | for Supabase storage | project URL |
| `SUPABASE_SERVICE_KEY` | for Supabase storage | server-only service role key |
| `STORAGE_BACKEND` | no | `auto` (default), `supabase`, or `sqlite` |
| `CORS_ORIGINS` | production | comma-separated allowed origins |
| `ALLOW_VERCEL_PREVIEWS` | no | allow `https://*.vercel.app` origins (default true) |
| `MAX_EVIDENCE` | no | default 6 (fits Groq free-tier 8,000 tokens/minute) |
| `RATE_LIMIT_PER_MINUTE` | no | default 120 |
| `BENCHMARK_EVAL_LIMIT` | no | default 12 |

Frontend: only `VITE_API_BASE_URL` (public base URL of the API, no trailing slash). Never put keys in `VITE_` variables.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Service and configuration status |
| GET | `/api/config` | Public configuration (bank IDs, model name, storage) |
| GET | `/api/demo/samples` | Sample incidents for the Analyze form |
| POST | `/api/incidents/analyze` | Analyze an incident (with or without Hindsight memory) |
| GET | `/api/incidents` | Recent incidents |
| GET | `/api/incidents/{id}` | Incident, stored analyses and feedback |
| POST | `/api/incidents/{id}/feedback` | Human-verified feedback → retain in Hindsight |
| POST | `/api/feedback/{id}/retry` | Retry a pending Hindsight retain |
| GET | `/api/memory/events` | Memory audit trail |
| GET | `/api/memory/stats` | Feedback and memory counters |
| POST | `/api/memory/seed` | Seed synthetic history into the demo bank (idempotent) |
| POST | `/api/patterns/reflect` | Hindsight Reflect report |
| GET | `/api/patterns/latest` | Latest stored report |
| POST | `/api/benchmark/run` | Run the benchmark (limit 1–50) |
| GET | `/api/benchmark/latest` | Latest stored benchmark run |
| GET | `/api/benchmark/datasets` | Dataset summary |

Errors use one shape: `{"error": {"code", "message", "details": []}}`. Upstream error bodies are never returned.

## Benchmark

Method: the 80 synthetic history incidents are seeded into `fixmemory-ai-bench`. The same model, prompt, JSON schema and guardrail run on each of the 20 held-out evaluation incidents twice: with recalled Hindsight evidence and without. Scoring is deterministic keyword-group matching against ground truth, including 7 cases with a known failed fix.

The latest real report is generated by `python scripts/run_benchmark.py` into [`docs/BENCHMARK.md`](docs/BENCHMARK.md); raw per-incident outputs are in [`data/benchmark_results.json`](data/benchmark_results.json) and the run is stored in Supabase (`fixmemory_benchmark_runs`). No numbers are typed by hand.

## Testing

```bash
cd backend
python -m pytest -m "not live" -q      # 79 tests, mocked Hindsight/Groq, SQLite temp storage
python -m pytest -m live -q            # real Hindsight and Groq contract tests (needs keys)
```

Non-live tests cover redaction, Pydantic validation, storage adapters, Hindsight and Groq clients (retries, timeouts, safe errors), evidence ranking and compatibility, the guardrail, full analysis flow (with memory, without memory, recall failure), feedback and pending-retry, patterns, benchmark scoring and API routes. Live tests check real Retain → Recall in a new client, Reflect structured output, and a Groq JSON call. Evidence: `docs/evidence/live-pytest-20261216.txt`, `docs/evidence/live-e2e-20261216.txt`.

CI (`.github/workflows/ci.yml`) runs the non-live tests, the frontend build, a bundle secret check, and a tracked-file secret scan.

## Security and privacy

- API keys exist only in server environment variables; the browser talks only to the FastAPI backend.
- Logs are sanitized (password, token, API key, bearer, connection-string and private-key patterns replaced) before storage or any model call; `redacted_count` is shown in the UI.
- Hindsight metadata and tags never include raw logs.
- Rate limiting (per IP, default 120/min), 1 MB body limit, security headers, CORS allow-list, no credentials in CORS, generic error messages, no stack traces in responses.
- Supabase tables are prefixed `fixmemory_`, have RLS enabled, and have no public policies; only the server service key is used. Migration: `supabase/migrations/0001_init.sql`.
- Demo data is synthetic. No production incident data is included.

## Deployment

- **Backend — Render:** Blueprint `render.yaml` (runtime Python, `backend` root directory) or manual: build `pip install -r backend/requirements.txt`, start `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT`, health check `/api/health`. Set the secret env vars `HINDSIGHT_API_KEY`, `GROQ_API_KEY`, `SUPABASE_SERVICE_KEY` in the dashboard; `SUPABASE_URL` and other values are in `render.yaml`. A container option is `backend/Dockerfile` (build from the repo root).
- **Frontend — Vercel:** import the repo, set Root Directory to `frontend`, add `VITE_API_BASE_URL` = the Render URL, deploy. `frontend/vercel.json` sets the Vite build and SPA rewrite. After the first deploy, put the Vercel URL in Render's `CORS_ORIGINS` (Vercel preview URLs are allowed by `ALLOW_VERCEL_PREVIEWS=true`).
- **Database — Supabase:** apply `supabase/migrations/0001_init.sql` (already applied on project `ritubswqivorqvsksfex`).

## Limitations

- Evaluation uses synthetic incidents (80 memory-training, 20 held-out), one run per incident per mode. It shows behavior on this test set, not general performance.
- Keyword-group scoring can miss a correct answer phrased with different words; raw outputs are published for re-scoring.
- Hindsight recall returns some derived facts without metadata; these are treated as `unverified` and rank below verified records.
- With-memory mode is slower (recall adds latency) and uses more tokens; the benchmark reports both.
- Groq's free tier allows 8,000 tokens per minute, so full benchmark runs take about 10 minutes and interactive calls can wait briefly on a rate limit.

## Docs

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — components, data model, API contract, security, deployment
- [`docs/HINDSIGHT_INTEGRATION.md`](docs/HINDSIGHT_INTEGRATION.md) — real Hindsight payloads, ranking, guardrail, live proof
- [`docs/BENCHMARK.md`](docs/BENCHMARK.md) — generated real benchmark report
- [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md) — 5-minute timed demo
- [`docs/PRESENTATION_OUTLINE.md`](docs/PRESENTATION_OUTLINE.md) — slide outline mapped to judging criteria
- [`docs/SUBMISSION_CHECKLIST.md`](docs/SUBMISSION_CHECKLIST.md) — submission checklist
- [`docs/TESTING_STRATEGY.md`](docs/TESTING_STRATEGY.md) — test plan
- [`PROJECT_PLAN.md`](PROJECT_PLAN.md), [`TASKS.md`](TASKS.md), [`AGENTS.md`](AGENTS.md) — plan, task evidence and working rules
