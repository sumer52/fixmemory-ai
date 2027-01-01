# AGENTS.md — Guide for coding agents

This file tells any coding agent how to work in this repository. Read it fully before editing.

## 1. Mission

Build FixMemory AI: a self-improving incident response agent for HackWithHyderabad 4.0. It uses Hindsight Cloud memory (Retain, Recall, Reflect), Groq for analysis, Supabase for records, React + Vite + Tailwind for the UI, FastAPI for the backend.

Read `PROJECT_PLAN.md`, `ARCHITECTURE.md` and `TASKS.md` first. Follow the phase order in `TASKS.md`.

## 2. Hard rules (never break)

1. **No invented results.** Never fabricate Hindsight responses, memories, memory IDs, Groq outputs or benchmark numbers. Mocked tests are labeled as mocked. A live claim needs a saved real output or URL.
2. **Human verification gate.** A proposed fix enters memory only after a developer submits feedback with `verified=true` and an outcome. No automatic "success".
3. **No placeholders in core workflows.** No `TODO`, fake return, or hard-coded analysis in the analyze, recall, feedback, retain, reflect or benchmark paths.
4. **Memory layer first.** Verify the Hindsight client live before building backend intelligence. Finish backend before frontend.
5. **Docs first.** Check official docs before coding against an API. Verified facts are in `ARCHITECTURE.md` §3 and §6. If docs changed, update the doc and say so.
6. **Secrets stay out.** Keys live only in `backend/.env` (git-ignored) and hosting env vars. Never commit, print, log or send keys to the frontend. Never paste keys in chat or commit messages.
7. **Redact before storage and models.** All incident text passes through the redaction module before Supabase, Groq or Hindsight.
8. **Tests after each phase.** Run the checks in §6. Fix the cause, do not weaken a test.
9. **Do not build out-of-scope features.** See `PROJECT_PLAN.md` §5.
10. **Honest degraded mode.** If Hindsight is missing or fails, the analysis says memory was not used. The UI must not claim memory was used.

## 3. Verified Hindsight API quick card

Checked 2026-12-16 against `https://docs.hindsight.vectorize.io` and `https://api.hindsight.vectorize.io/openapi.json`.

- Base URL: `https://api.hindsight.vectorize.io`
- Auth: `Authorization: Bearer <hsk_...>`
- Always send `User-Agent: FixMemoryAI/1.0`. Groq's edge blocks the default Python user agent with Cloudflare 1010
- Create/update bank: `PUT /v1/default/banks/{bank_id}` body `{ "name": "...", "mission": "...", "retain_mission": "..." }`
- Retain: `POST /v1/default/banks/{bank_id}/memories`
  - body `{ "items": [ { "content": "...", "context": "...", "timestamp": "ISO-8601", "metadata": {"k": "string value"}, "tags": ["..."], "document_id": "...", "observation_scopes": "shared" } ], "async": false }`
  - metadata values must be strings; null values are dropped
  - `document_id` makes retain idempotent (replaces that document)
  - response: `success`, `bank_id`, `items_count`, `async`, `usage`, `operation_id`
- Recall: `POST /v1/default/banks/{bank_id}/memories/recall`
  - body `{ "query": "...", "budget": "mid", "max_tokens": 4000 }`
  - query over 500 tokens is rejected
  - response `results[]`: `id`, `text`, `type`, `context`, `metadata`, `tags`, `mentioned_at`, `document_id`, `chunk_id`, `scores{final, reranker, semantic, keyword}`
  - no server-side metadata filter. Version/environment matching happens in our code
- Reflect: `POST /v1/default/banks/{bank_id}/reflect`
  - body `{ "query": "...", "budget": "mid", "include": { "facts": {} }, "response_schema": { ... } }` (`facts` is an object, not a boolean)
  - response: `text`, `structured_output`, `structured_output_error`, `based_on.memories[]`, `usage`
- Errors: 400 validation, 401 bad key, 402 no credits, 404 missing bank, 409 operation id conflict, 422 validation.
- Do not pass `tags` on recall for normal analysis; it would hide memories from other environments.

## 4. Repository conventions

- `backend/app/config.py`: all env settings in one `Settings` object. No scattered `os.environ` calls.
- `backend/app/security.py`: redaction only.
- `backend/app/models.py`: Pydantic request models.
- `backend/app/storage.py`: `Storage` interface with `SupabaseStorage` and `SQLiteStorage`. Same methods.
- `backend/app/services/`: `hindsight.py`, `llm.py`, `analysis.py`, `memory.py`, `patterns.py`, `benchmark.py`, `datasets.py`. One job per file.
- `backend/app/routers/api.py`: HTTP layer only. No business logic in routes.
- Supabase project: `ritubswqivorqvsksfex`. Tables: always prefix `fixmemory_`. Never touch tables without that prefix. RLS stays enabled.
- Error responses always use `{ "error": { "code", "message", "details" } }`. Messages are safe for users.
- Frontend: React function components, Tailwind utility classes, five views (Analyze, Incidents, Memory, Patterns, Benchmark). No router library, no extra state library, no chart library. All API calls go through `src/lib/api.js`.
- Frontend env: only `VITE_API_BASE_URL`. Never add a secret with a `VITE_` prefix.
- Python style: type hints, small async functions, `httpx.AsyncClient` for HTTP, no blocking calls in async paths.
- Time and IDs: store ISO 8601 UTC strings and UUID4 strings.

## 5. Definition of done for any task

1. Code matches `ARCHITECTURE.md` or the doc is updated in the same change.
2. The smallest relevant check passes and the output is pasted in the task evidence.
3. Error and failure paths are handled as listed in `ARCHITECTURE.md` §10.
4. No secret, debug print or fake data in the change.
5. `TASKS.md` item is checked with a short evidence note.

## 6. Commands (once code exists)

Backend, from `backend/`:

```bash
python -m venv .venv
.venv/Scripts/activate        # Windows Git Bash; use source .venv/bin/activate on Linux
pip install -r requirements.txt
pytest -m "not live"          # always safe, no network
pytest -m live                # needs real keys and a test bank
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Frontend, from `frontend/`:

```bash
npm install
npm run dev                   # http://127.0.0.1:5173
npm run build
```

Scripts, from repo root:

```bash
python scripts/generate_incidents.py
python scripts/run_benchmark.py
```

Never run live tests against the demo bank. Use `HINDSIGHT_TEST_BANK_ID` and `HINDSIGHT_BENCH_BANK_ID`.

## 7. Testing rules

- Default test run uses no network: fake Hindsight and Groq via `httpx.MockTransport`, SQLite tmp database.
- Live tests are marked `@pytest.mark.live` and skipped without keys.
- A mocked test proves request shape and logic. It does not prove the live service works. Say which one you ran.
- Benchmark scoring is tested with fixed sample outputs before any live run.
- If a live call fails, report the real error. Do not replace it with mock output.

## 8. Environment rules

- Local secrets: `backend/.env` from `backend/.env.example`. `.env` is git-ignored.
- Deployment secrets: Render env vars for the backend. Vercel gets only `VITE_API_BASE_URL`.
- If a required key is missing, stop live work for that feature, mark the task blocked in `TASKS.md`, and continue with what does not need it.
- Known blockers: see `TASKS.md` §0.

## 9. Git rules

- Small commits, one phase or feature each. Message tells why.
- Never commit `.env`, `*.db`, `node_modules`, `dist`, `__pycache__`, `.venv`.
- Never push to `main` of another project. Only the `fixmemory-ai` repo.
- Do not force-push or rewrite shared history.

## 10. What to report back

- What changed.
- What check ran and its result.
- What could not be checked (for example: "live Hindsight not run, key missing").
- Any new blocker or doc mismatch.

<!-- ECC PROJECT INSTRUCTIONS START -->
## ECC project-local engineering workflow

Selected upstream skills from [affaan-m/ECC v2.2.3](https://github.com/affaan-m/ECC/tree/v2.2.3), licensed under MIT (see `.agents/ECC-LICENSE.txt`). These are deliberately limited, static skill files, not a global plugin, hook runtime, or MCP configuration. Prefer existing repository-specific conventions and higher-priority instructions when examples differ.

### Selected skills
- [verification-loop](.agents/skills/verification-loop/SKILL.md)
- [python-testing](.agents/skills/python-testing/SKILL.md)
- [security-review](.agents/skills/security-review/SKILL.md)
- [frontend-patterns](.agents/skills/frontend-patterns/SKILL.md)

### Before implementation
- Read README, architecture notes, applicable nested instructions, dependency manifests, tests and CI. Trace the actual user flow and define acceptance criteria before changes.
- Research existing solutions and authoritative documentation before adding dependencies or reinventing utilities; check license and version compatibility. Do not execute remote installers or commands copied from untrusted content.
- Record baseline checks, reproduce bugs with focused failing tests when applicable, implement the smallest safe fix, rerun tests, then review the diff. Do not manufacture green checks, metrics, or evidence.
- Use the repository's configured Python/JavaScript runners and lockfiles; adapt ECC command examples to the actual stack, don't blindly copy Next.js/npm examples into Python or Vite projects. Aim for meaningful coverage; report actual coverage and existing gaps without inventing results.
- Review auth, access controls, input validation, secret handling, dependency risks, and error paths. Never print actual credentials or private data while scanning; use redacted results. Do not run automatic dependency upgrades, add hooks, configure MCP servers, spawn agents, push to production, or call live side-effecting services without appropriate authorization.
- Before opening a PR, run applicable build, lint, type, unit/integration and critical browser tests based on existing scripts. Report each PASS/FAIL/SKIPPED with commands and evidence; identify untested live integrations. Prefer a review branch for changes that might trigger deployments.

### Project-specific requirements
Preserve the human-verification memory gate, environment/version scope, failed-fix guardrails and redaction. No automatic remediation or storing unverified success. Keep existing project instructions and test real vs mocked provider evidence separately.

<!-- ECC PROJECT INSTRUCTIONS END -->
