# FixMemory AI — Tasks

Status marks: `[ ]` open, `[x]` done **with evidence**, `[!]` blocked, `[-]` out of scope.
Every checked task must link evidence (command output, test name, URL, saved file). No task is checked because code "looks done".

## 0. Facts and blockers

| Fact | Impact | Owner | Status |
| --- | --- | --- | --- |
| Supabase | Free project limit reached (2 of 2). Project `krmayhgoqvludrzyoxoz` fails database password auth. Project `ritubswqivorqvsksfex` works; `fixmemory_*` tables created there with RLS | Use project `ritubswqivorqvsksfex`, tables prefixed `fixmemory_`, RLS on. Never touch other tables | Builder | Done (migration applied) |
| `HINDSIGHT_API_KEY` not set | Blocks live memory, live benchmark, learning demo | User | Resolved: live smoke PASS |
| `GROQ_API_KEY` in shell returns HTTP 401 | Blocks analysis, benchmark, live evaluation | User | Resolved: valid key added; needs `User-Agent: FixMemoryAI/1.0` |
| Vercel MCP returned "Not authorized" | Blocks automated frontend deploy | Builder retries / user fallback | `[!]` |
| Hindsight promo code `MEMHACK1218` gives $50 credits | Add in Hindsight Billing | User | Open |
| Problem statement requires Band AI desktop | Install and use in demo/content | User | Open |

## Phase 0 — Setup and live capability checks

| ID | Task | Depends | Evidence required | Status |
| --- | --- | --- | --- | --- |
| P0-1 | Create docs, folder structure, `.gitignore`, env templates | — | Files exist | `[x]` planning turn |
| P0-2 | User creates Hindsight Cloud account, adds promo code, creates bank and `hsk_` key | — | Key set in local `.env` only | `[x]` live smoke: PUT bank 200, retain 200, recall matched, reflect 200 (`docs/evidence/live-smoke-20261216.txt`) |
| P0-3 | User creates valid Groq API key | — | Model list call returns 200 | `[x]` models 200, `openai/gpt-oss-120b` present, JSON call 200 (same evidence) |
| P0-4 | Apply Supabase migration (`fixmemory_*` tables, indexes, RLS) | — | Migration output + table list | `[x]` migration `fixmemory_init_tables` applied on `ritubswqivorqvsksfex` |
| P0-5 | Live smoke script: Hindsight bank + retain/recall round trip on test bank | P0-2 | Saved real output with memory ID | `[x]` recall matched id `710416bf-969f-4af7-a7ef-e060650bce21` |
| P0-6 | Live smoke script: Groq JSON call with usage | P0-3 | Saved real output | `[x]` usage `total_tokens: 232` |
| P0-7 | Verify no secrets tracked by git | P0-1 | `git ls-files` check | `[ ]` |

**Phase 0 gate:** P0-2..P0-6 done with real output. Until then, Phases 1–6 may proceed only with mocked tests and must be marked "not live-verified".

## Phase 1 — Memory layer (first code phase)

| ID | Task | Depends | Evidence required | Status |
| --- | --- | --- | --- | --- |
| P1-1 | `HindsightClient` config: base URL, bearer auth, bank ID, timeouts | P0-1 | Unit test on headers/URL | `[ ]` |
| P1-2 | `ensure_bank` using `PUT /v1/default/banks/{bank_id}` with mission fields, once per bank per process | P1-1 | Mock contract test + live test | `[ ]` |
| P1-3 | `retain(items)` sync with metadata strings, tags, `document_id`, `observation_scopes` | P1-2 | Mock request body test | `[ ]` |
| P1-4 | `recall(query, budget, max_tokens)` parsing `results[]` and scores | P1-2 | Mock parsing test | `[ ]` |
| P1-5 | `reflect(query, schema)` parsing `structured_output`, `based_on`, `usage`, `structured_output_error` | P1-2 | Mock parsing test | `[ ]` |
| P1-6 | Error mapping + retry (2 retries on 429/5xx/timeout; none on 4xx business errors) | P1-3..5 | Failure injection tests | `[ ]` |
| P1-7 | "Not configured" state when key absent | P1-1 | Unit test | `[ ]` |
| P1-8 | Live test: retain, then recall from a new client instance | P0-2, P1-3..4 | Saved real output | `[ ]` |
| P1-9 | Live test: reflect on test bank | P0-2, P1-5 | Saved real output | `[ ]` |

**Phase 1 gate:** P1-8 passes live. The memory layer is verified before backend logic and frontend.

## Phase 2 — Backend intelligence and API

| ID | Task | Depends | Evidence required | Status |
| --- | --- | --- | --- | --- |
| P2-1 | Config module + env loading; fail-safe defaults | P0-1 | Import test | `[ ]` |
| P2-2 | Redaction module + tests for each secret pattern and `redacted_count` | P2-1 | Unit tests | `[ ]` |
| P2-3 | Pydantic models: incident, analysis, feedback, pattern report | P2-1 | Validation tests | `[ ]` |
| P2-4 | Storage adapter: Supabase REST + SQLite fallback, same methods | P0-4, P2-1 | Storage tests on SQLite; live Supabase check | `[ ]` |
| P2-5 | Groq client: JSON mode, timeout, retry, safe errors, invalid JSON repair | P0-3 | Mock tests: 200, 401, 429, bad JSON | `[ ]` |
| P2-6 | Evidence builder: outcome parse, compatibility rules, ranking, cap 8 | P1-4, P2-3 | Unit tests per rule | `[ ]` |
| P2-7 | Analysis service: redact → save → recall → Groq → citations check → guardrail → save | P2-2..6 | Integration test with fake Hindsight/Groq | `[ ]` |
| P2-8 | Degraded mode when Hindsight missing or recall fails | P2-7 | Tests for missing key, timeout, 500 | `[ ]` |
| P2-9 | Deterministic guardrail: exact failed-fix block, ban, promote alternative, withhold if none | P2-6, P2-7 | Unit + integration tests | `[ ]` |
| P2-10 | Feedback endpoint: require `verified=true`, save, retain, audit event | P1-3, P2-4 | API tests success/failed/partial/invalid | `[ ]` |
| P2-11 | Retain failure path: keep feedback, mark pending, retry endpoint syncs | P2-10 | Test fail then retry success; idempotent `document_id` | `[ ]` |
| P2-12 | Patterns service + endpoint using Reflect with schema, saved report | P1-5, P2-4 | API test with fake Reflect; 503 without key | `[ ]` |
| P2-13 | FastAPI app: routers, error handlers, rate limit, CORS, security headers | P2-7..12 | API tests incl. 422/429/404/500 | `[ ]` |
| P2-14 | Memory stats, memory events, incidents list/detail, config, health, demo samples endpoints | P2-4 | API tests | `[ ]` |
| P2-15 | Full backend test suite green | P2-1..14 | pytest output | `[ ]` |

**Phase 2 gate:** every backend acceptance criterion in `PROJECT_PLAN.md` §7 has evidence. Backend is complete before frontend work starts.

## Phase 3 — Synthetic data and real benchmark

| ID | Task | Depends | Evidence required | Status |
| --- | --- | --- | --- | --- |
| P3-1 | Data generator: 8 families × 3 history variants (24) with realistic logs | P2-3 | JSON files + schema check output | `[ ]` |
| P3-2 | Eval set: 12 held-out incidents with ground-truth keyword groups and forbidden-fix groups | P3-1 | Schema check; no ID overlap | `[ ]` |
| P3-3 | Benchmark seeder: idempotent retain of history into `fixmemory-ai-bench` | P1-3, P0-2 | Real seed output with count/usage | `[ ]` |
| P3-4 | Benchmark runner: with vs without memory, raw outputs, metrics by code, saves to DB + JSON | P2-7, P3-3 | Unit tests on scoring with fixed samples | `[ ]` |
| P3-5 | Blocked-run behavior without keys: writes no numbers | P3-4 | Test | `[ ]` |
| P3-6 | Real benchmark run on 12 eval incidents | P0-2, P0-3, P3-3..4 | Saved raw outputs + report | `[ ]` |
| P3-7 | `docs/BENCHMARK.md` generated from real run with limits section | P3-6 | File with run metadata | `[ ]` |

**Phase 3 gate:** P3-6 completed live. If keys are missing, P3-6 and P3-7 stay open and the UI shows "Not measured yet".

## Phase 4 — Frontend dashboard

| ID | Task | Depends | Evidence required | Status |
| --- | --- | --- | --- | --- |
| P4-1 | Vite + React + Tailwind scaffold, API client, env var `VITE_API_BASE_URL` | P2-13 | `npm run build` output | `[ ]` |
| P4-2 | Layout: sidebar/tabs, header status pills, responsive shell | P4-1 | Screenshots at 375/768/1440 | `[ ]` |
| P4-3 | Analyze form + validation + sample loader + sanitized preview | P4-1, P2-14 | Screenshot + manual run on live API | `[ ]` |
| P4-4 | Result view: root cause, fix, steps, alternatives, avoided fixes, guardrail alert, version notes | P4-3 | Screenshot of with-memory result | `[ ]` |
| P4-5 | Evidence cards: memory ID, text, outcome, compatibility, score, metadata | P4-4 | Screenshot | `[ ]` |
| P4-6 | Feedback form with verified checkbox, outcomes, sync status, retry button | P4-4, P2-10..11 | Screenshot pending then synced | `[ ]` |
| P4-7 | Incidents view: list + detail | P4-1 | Screenshot | `[ ]` |
| P4-8 | Memory view: stats + events + retry | P4-1, P2-14 | Screenshot | `[ ]` |
| P4-9 | Patterns view: Reflect button, report cards, sources, empty/error states | P4-1, P2-12 | Screenshot with real report | `[ ]` |
| P4-10 | Benchmark view: dataset counts, real report table/bars, run control, "not measured" state | P4-1, P3-4 | Screenshot with real report | `[ ]` |
| P4-11 | Degraded and error states for missing Hindsight/Groq | P4-2 | Screenshots | `[ ]` |
| P4-12 | Frontend build clean; no secret strings in bundle | P4-1..11 | Build output + grep | `[ ]` |

**Phase 4 gate:** screenshots of all live views, and no UI text claims Hindsight was used in degraded mode.

## Phase 5 — Hardening and QA

| ID | Task | Depends | Evidence required | Status |
| --- | --- | --- | --- | --- |
| P5-1 | CI workflow: backend pytest, frontend build | P2-15, P4-12 | GitHub Actions green run URL | `[ ]` |
| P5-2 | Secret scan of repo | P4-12 | `git grep` output empty | `[ ]` |
| P5-3 | Error-safety review: no stack traces, no upstream body leak, no raw logs with secrets | P2-13 | Review notes + tests | `[ ]` |
| P5-4 | CORS check from deployed frontend origin and a rejected origin | P2-13 | Command output | `[ ]` |
| P5-5 | 10 sequential analyze calls: no errors, stable latency | deployed API | Saved timing output | `[ ]` |
| P5-6 | Clean-clone README walkthrough | P5-1 | Notes of steps that worked | `[ ]` |

## Phase 6 — Deployment and submission

| ID | Task | Depends | Evidence required | Status |
| --- | --- | --- | --- | --- |
| P6-1 | Create public GitHub repo `sumer52/fixmemory-ai`; push clean code | P5-1 | Repo URL | `[ ]` |
| P6-2 | Deploy backend on Render with env vars (never committed) | P6-1, P0-2, P0-3 | Live `/api/health` shows configured | `[ ]` |
| P6-3 | Deploy frontend on Vercel with `VITE_API_BASE_URL` | P6-1, P6-2 | Live URL loads and calls API | `[ ]` |
| P6-4 | Confirm live Supabase tables receive records | P6-2 | Row counts | `[ ]` |
| P6-5 | Seed live demo memory with a small curated history subset | P6-2 | Memory stats show records | `[ ]` |
| P6-6 | Live end-to-end proof: incident A → verify success → new session incident B recalls A | P6-2, P6-3 | Screenshots + memory ID | `[ ]` |
| P6-7 | Live guardrail proof: incident with failed memory does not repeat failed fix | P6-5 | Screenshot + analysis ID | `[ ]` |
| P6-8 | Live Reflect proof on demo bank | P6-5 | Screenshot + sources | `[ ]` |
| P6-9 | Live benchmark on deployed API or local runner with same code | P3-6 | Report + UI screenshot | `[ ]` |
| P6-10 | README complete with live links, setup, architecture, Hindsight explanation | P6-2..9 | File | `[ ]` |
| P6-11 | Architecture diagram file in `docs/` | P6-1 | Image or Mermaid file | `[ ]` |
| P6-12 | `docs/HINDSIGHT_INTEGRATION.md` | P6-6..8 | File with real memory IDs | `[ ]` |
| P6-13 | Demo script (`docs/DEMO_SCRIPT.md`) rehearsed under 5 minutes | P6-6..9 | Timed rehearsal note | `[ ]` |
| P6-14 | Presentation outline (`docs/PRESENTATION_OUTLINE.md`) mapped to judging criteria | P6-10 | File | `[ ]` |
| P6-15 | Submission checklist (`docs/SUBMISSION_CHECKLIST.md`) all checked | P6-1..14 | File | `[ ]` |
| P6-16 | Demo video recorded | P6-13 | Video link | `[ ]` |
| P6-17 | Article and social posts per content guide | P6-16 | Links | `[ ]` |
| P6-18 | Band AI desktop used and shown | P0 facts | Note/screenshot in submission checklist | `[ ]` |

## Completion checklist (final)

- [ ] Working application on live URLs
- [ ] Clean public GitHub repository
- [ ] README with real links and real numbers
- [ ] Architecture diagram
- [ ] Hindsight integration explanation with real memory IDs
- [ ] Real benchmark report (not synthetic numbers)
- [ ] Deployment configuration (Render, Vercel, Supabase migration, env templates)
- [ ] Demo script
- [ ] Presentation outline
- [ ] Hackathon submission checklist
- [ ] Automated tests green in CI
- [ ] No secret in repo
- [ ] Every "not verified" item removed or clearly marked
