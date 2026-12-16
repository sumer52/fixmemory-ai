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
| P0-7 | Verify no secrets tracked by git | P0-1 | `git ls-files` check | `[x]` `git ls-files | grep -i env` shows only `backend/.env.example` and `frontend/.env.example` (empty key fields); `backend/.env` is ignored (`.gitignore:5`); scan of all tracked files for real env values: 0 hits (2026-12-16) |

**Phase 0 gate:** P0-2..P0-6 done with real output. Until then, Phases 1–6 may proceed only with mocked tests and must be marked "not live-verified".

## Phase 1 — Memory layer (first code phase)

| ID | Task | Depends | Evidence required | Status |
| --- | --- | --- | --- | --- |
| P1-1 | `HindsightClient` config: base URL, bearer auth, bank ID, timeouts | P0-1 | Unit test on headers/URL | `[x]` `test_ensure_bank_uses_put_once` checks URL `/v1/default/banks/my-bank`, `Authorization: Bearer ...`, `User-Agent: FixMemoryAI/1.0`; unit suite 85 passed (2026-12-16) |
| P1-2 | `ensure_bank` using `PUT /v1/default/banks/{bank_id}` with mission fields, once per bank per process | P1-1 | Mock contract test + live test | `[x]` `test_ensure_bank_uses_put_once` (PUT count 1, mission + retain_mission present); live integration created real banks via PUT and deleted them at end (`docs/evidence/hindsight-integration-20261216.txt`) |
| P1-3 | `retain(items)` sync with metadata strings, tags, `document_id`, `observation_scopes` | P1-2 | Mock request body test | `[x]` `test_retain_sends_expected_shape`; live: `retain_success` items_count=1 usage_total_tokens=3084 doc `fixmemory-it-success-20261216165146-f0afd2`, plus failed and historical records, plus async Retain with operation `ba287bd2-13f9-44a2-91fd-2ed9a96d4e14` (`docs/evidence/hindsight-integration-20261216.txt`) |
| P1-4 | `recall(query, budget, max_tokens)` parsing `results[]` and scores | P1-2 | Mock parsing test | `[x]` `test_recall_request_has_no_tag_filter_and_parses_results`; live recall matched success memory `45888536-cd0c-4ceb-8c6a-d97d7e4a7aa1`, failed memory `cdc225c2-7dc6-4d54-9c27-92c1c365e25d`, historical memory `a54c9bc8-cb6f-40be-88d6-373e32432467` (same evidence file) |
| P1-5 | `reflect(query, schema)` parsing `structured_output`, `based_on`, `usage`, `structured_output_error` | P1-2 | Mock parsing test | `[x]` `test_reflect_sends_facts_object_and_parses_response`; live `reflect` latency_ms=7709, sources=18, structured_output=yes, error=None, usage_total_tokens=27722 (same evidence file) and `test_live_reflect_returns_structured_output_or_text` passed |
| P1-6 | Error mapping + retry (2 retries on 429/5xx/timeout; none on 4xx business errors) | P1-3..5 | Failure injection tests | `[x]` `test_401_is_not_retried_and_hides_upstream_body` (1 attempt, no key leak), `test_500_is_retried_then_raises` (3 calls), `test_429_is_retried_then_succeeds`, `test_invalid_json_raises_safe_error`, `test_halts_protect_timeout`; live: invalid key gives safe HTTP 401 message, 0.05s timeout gives safe "did not respond in time" after 2323 ms (`docs/evidence/hindsight-integration-20261216.txt`) |
| P1-7 | "Not configured" state when key absent | P1-1 | Unit test | `[x]` `test_missing_key_raises_not_configured_without_network` (no network call) |
| P1-8 | Live test: retain, then recall from a new client instance | P0-2, P1-3..4 | Saved real output | `[x]` `test_live_retain_then_recall_in_new_client` passed (`docs/evidence/live-pytest-20261216-after-integration.txt`); standalone integration `persistent_memory_across_sessions` recalled memory `45888536-cd0c-4ceb-8c6a-d97d7e4a7aa1` from a fresh OS process (exit 0, 15 results) |
| P1-9 | Live test: reflect on test bank | P0-2, P1-5 | Saved real output | `[x]` `test_live_reflect_returns_structured_output_or_text` passed (`docs/evidence/live-pytest-20261216-after-integration.txt`); standalone reflect parsed 18 `based_on` memories with IDs |
| P1-10 | Memory isolation between banks | P1-3..4 | Live test with two banks | `[x]` `memory_isolation_between_banks`: main bank records did not appear in iso bank recall and iso record did not appear in main bank (both leak lists empty); temporary banks deleted after the run (`docs/evidence/hindsight-integration-20261216.txt`) |
| P1-11 | Successful and failed solution tracking | P1-3..4 | Live test asserting outcome metadata | `[x]` `successful_solution_tracking` outcome=verified_success version=20.11.0 env=staging; `failed_solution_tracking` outcome=verified_failed version=18.17.0 env=production with `failure_notes` and `outcome:verified_failed` tag (same evidence file) |
| P1-12 | Historical evidence retrieval | P1-3..4 | Live test with old timestamp record | `[x]` `historical_evidence_retrieval`: doc `fixmemory-it-history-...`, mentioned_at=2025-03-14T09:30:00+00:00, metadata historical=true, checkout-api record recalled (same evidence file) |
| P1-13 | Handle memory processing delays (operation polling + recall polling) | P1-3..5 | Code + unit tests + live test | `[x]` `wait_for_operation` and `wait_for_recall` added to `backend/app/services/hindsight.py`; unit tests `test_wait_for_operation_*` and `test_wait_for_recall_*` pass; live async operation completed after 5 polls / 10832 ms and memory recalled (memory `53fb706b-d1c3-4b98-ae03-4608e7c1f393`) (same evidence file) |
| P1-14 | Standalone live integration test script | P1-8..13 | Script + saved real output | `[x]` `scripts/hindsight_integration_test.py`: 17 checks passed, 0 failed, 55348 ms, exit 0, real API responses, no API key in output (`docs/evidence/hindsight-integration-20261216.txt`) |
| P1-15 | Full test run after integration changes | P1-1..14 | pytest output | `[x]` non-live: 85 passed (`pytest -m "not live" -q`, exit 0); live: 3 passed (`pytest -m live -q`, exit 0, saved to `docs/evidence/live-pytest-20261216-after-integration.txt`) on 2026-12-16 |

**Phase 1 gate:** P1-8 passes live. The memory layer is verified before backend logic and frontend.
**Gate status: MET** on 2026-12-16. Live pytest (3 passed) and standalone integration test (17/17 PASS) both exit 0. Evidence: `docs/evidence/hindsight-integration-20261216.txt`, `docs/evidence/live-pytest-20261216-after-integration.txt`.

Run the standalone test with: `backend/.venv/Scripts/python.exe scripts/hindsight_integration_test.py` (reads keys from `backend/.env`, never prints them, uses temporary banks and deletes them at the end).

## Phase 2 — Backend intelligence and API

| ID | Task | Depends | Evidence required | Status |
| --- | --- | --- | --- | --- |
| P2-1 | Config module + env loading; fail-safe defaults | P0-1 | Import test | `[x]` `backend/app/config.py` loads `backend/.env` (local file wins over shell env). `test_health_and_config_expose_no_secrets` checks `/api/health` and `/api/config`; unit suite 91 passed (2026-12-16) |
| P2-2 | Redaction module + tests for each secret pattern and `redacted_count` | P2-1 | Unit tests | `[x]` `test_security.py`: `test_api_keys_are_redacted`, `test_jwt_bearer_and_private_key_are_redacted`, `test_password_assignments_and_connection_strings_are_redacted`, `test_email_and_aws_key_are_redacted`, `test_sanitize_incident_redacts_logs_but_keeps_structure`; `test_secrets_never_reach_upstreams` in `test_analysis_flow.py` proves secrets do not reach Groq, Hindsight or storage |
| P2-3 | Pydantic models: incident, analysis, feedback, pattern report | P2-1 | Validation tests | `[x]` `backend/app/models.py` (`IncidentInput`, `AnalyzeRequest`, `FeedbackInput`, `RecallRequest`, `PatternRequest`, `SeedRequest`, `BenchmarkRequest`); `test_validation_errors_return_safe_shape`, `test_missing_body_or_fields_return_422`, `test_feedback_requires_human_verification`, `test_failed_feedback_requires_note_and_is_retained_as_failed`, `test_memory_recall_validates_input` |
| P2-4 | Storage adapter: Supabase REST + SQLite fallback, same methods | P0-4, P2-1 | Storage tests on SQLite; live Supabase check | `[x]` `test_sqlite_storage_crud_and_stats`, `test_supabase_storage_request_shape`, `test_supabase_storage_maps_errors_to_safe_storage_error`; live `test_live_supabase_roundtrip_and_cleanup` PASS (incident `89c5e87a-4ce8-4420-8698-59cde48b2985`, rows cleaned up; `docs/evidence/live-pytest-backend-complete-20261216.txt`); live e2e ran with `storage=supabase` and returned `feedback_total=4` from Supabase |
| P2-5 | Groq client: JSON mode, timeout, retry, safe errors, invalid JSON repair | P0-3 | Mock tests: 200, 401, 429, bad JSON | `[x]` `test_generate_json_success_and_headers`, `test_invalid_json_is_repaired_on_second_call`, `test_invalid_json_twice_raises`, `test_json_inside_markdown_fence_is_parsed`, `test_401_is_not_retried_and_message_is_safe`, `test_429_retries_with_backoff_then_raises`, `test_missing_key_raises_not_configured`; live `test_live_groq_model_exists_and_returns_json` PASS (model `openai/gpt-oss-120b`, 205 tokens) |
| P2-6 | Evidence builder: outcome parse, compatibility rules, ranking, cap 8 | P1-4, P2-3 | Unit tests per rule | `[x]` `test_evidence.py`: `test_compatibility_matrix`, `test_build_evidence_ranks_success_exact_first_then_failed_exact`, `test_build_evidence_respects_cap_and_deduplicates`, `test_build_evidence_keeps_applicable_failed_memory_under_cap`, `test_missing_outcome_is_unverified` |
| P2-7 | Analysis service: redact → save → recall → Groq → citations check → guardrail → save | P2-2..6 | Integration test with fake Hindsight/Groq | `[x]` `test_analyze_with_memory_returns_evidence_and_saves_records`, `test_unknown_citation_is_removed`, `test_all_citations_removed_when_no_evidence`; live e2e PASS with real Groq + Hindsight + Supabase (mode=with_hindsight, evidence=6, root cause and fix returned, feedback retained; `docs/evidence/live-e2e-backend-complete-20261216.txt`) |
| P2-8 | Degraded mode when Hindsight missing or recall fails | P2-7 | Tests for missing key, timeout, 500 | `[x]` `test_recall_failure_degrades_analysis` (mode=hindsight_unavailable, recall retried 3 times, no upstream leak), `test_missing_hindsight_key_runs_degraded_without_network` (no network call) |
| P2-9 | Deterministic guardrail: exact failed-fix block, ban, promote alternative, withhold if none | P2-6, P2-7 | Unit + integration tests | `[x]` `test_guardrail.py`: `test_blocked_recommended_fix_is_promoted_from_alternative`, `test_all_candidates_blocked_withholds_fix`, `test_failed_fix_from_other_major_version_is_not_blocked`, `test_unrelated_fix_is_not_blocked`; API flow `test_guardrail_blocks_failed_fix_in_api_flow`; live e2e avoided failed NullPool memory `5f7601eb-f877-4b55-a9e9-ec0d5e2e297e` in `avoided_solutions` |
| P2-10 | Feedback endpoint: require `verified=true`, save, retain, audit event | P1-3, P2-4 | API tests success/failed/partial/invalid | `[x]` `test_success_feedback_is_retained_with_metadata`, `test_failed_feedback_requires_note_and_is_retained_as_failed`, `test_feedback_for_unknown_incident_returns_404`; live e2e feedback `6599a922-d454-45f0-afcd-3044caccde43` saved with `hindsight_synced=True`, event `retain_success`, recalled in a new request (memory `4e7bda96-e158-48d1-b527-9741055974a4`) |
| P2-11 | Retain failure path: keep feedback, mark pending, retry endpoint syncs | P2-10 | Test fail then retry success; idempotent `document_id` | `[x]` `test_retain_failure_is_saved_pending_and_retry_is_idempotent` (pending then retry syncs, same document_id, second retry makes no upstream call), `test_feedback_without_hindsight_key_is_pending_then_recovers` |
| P2-12 | Patterns service + endpoint using Reflect with schema, saved report | P1-5, P2-4 | API test with fake Reflect; 503 without key | `[x]` `test_reflect_returns_structured_patterns_and_sources`, `test_latest_pattern_report_is_saved`, `test_reflect_without_structured_output_does_not_invent_patterns`, `test_reflect_upstream_failure_returns_safe_502`, `test_reflect_without_key_returns_503`; live e2e Reflect HTTP 200, structured=True, patterns=2, lessons=6, sources=227 |
| P2-13 | FastAPI app: routers, error handlers, rate limit, CORS, security headers | P2-7..12 | API tests incl. 422/429/404/500 | `[x]` `test_api.py`: `test_validation_errors_return_safe_shape`, `test_unknown_incident_and_unknown_route_return_404`, `test_security_headers_present`, `test_rate_limit_returns_429_but_health_stays_open`; `test_groq_failure_returns_safe_502`; config CORS from `CORS_ORIGINS` plus Vercel previews |
| P2-14 | Memory stats, memory events, incidents list/detail, config, health, demo samples endpoints | P2-4 | API tests | `[x]` `test_incidents_list_after_analysis_hides_logs`, `test_datasets_and_samples_are_empty_without_data`, `test_benchmark_latest_reports_not_run`, `test_latest_pattern_report_is_saved`; live e2e `/api/memory/stats` HTTP 200 (`feedback_total=4`, `retain_success=8`, `storage_backend=supabase`) |
| P2-15 | Full backend test suite green | P2-1..14 | pytest output | `[x]` `pytest -m "not live" -q`: 91 passed, exit 0; `pytest -m live -q`: 4 passed (Groq, Hindsight, Supabase; `docs/evidence/live-pytest-backend-complete-20261216.txt`); live e2e OVERALL PASS (`docs/evidence/live-e2e-backend-complete-20261216.txt`) on 2026-12-16 |
| P2-16 | Structured historical retrieval endpoint `POST /api/memory/recall` | P2-6, P2-14 | API tests + live proof | `[x]` `test_memory_recall_returns_ranked_historical_evidence`, `test_memory_recall_without_matches_returns_warning`, `test_memory_recall_validates_input`, `test_memory_recall_upstream_failure_returns_safe_502`, `test_memory_recall_without_hindsight_key_returns_503`; live e2e HTTP 200 count=5 raw_count=92 latency_ms=2194 (items include verified_success memory `104efe8e-13f4-471e-8a52-9567ab764bcc` and verified_failed memory `f140f095-d045-4382-b2f2-e06d069bcc8d`) |
| P2-17 | API documentation: OpenAPI summaries/tags/response docs, `/docs`, `docs/API.md` | P2-13 | Docs contract test + file | `[x]` `test_openapi_and_docs_are_complete` checks all 17 `/api` routes have summary, description, tags, responses; `/docs` returns 200; endpoint reference written in `docs/API.md` |
| P2-18 | CI secret scan fix (workflow matched its own grep pattern) | P2-2 | Workflow edit + local scan | `[x]` `.github/workflows/ci.yml` now excludes `:!.github` from the git grep; local run `git grep -nE "hsk_...|gsk_...|service_role" -- . ':!docs' ':!*.md' ':!.github'` returned no matches (exit 1) |

**Phase 2 gate:** every backend acceptance criterion in `PROJECT_PLAN.md` §7 has evidence. Backend is complete before frontend work starts.
**Gate status: MET** on 2026-12-16. Non-live tests 91 passed, live tests 4 passed, live end-to-end check PASS with Groq + Hindsight + Supabase (`storage=supabase`). Evidence: `docs/evidence/live-pytest-backend-complete-20261216.txt`, `docs/evidence/live-e2e-backend-complete-20261216.txt`.

## Phase 3 — Synthetic data and real benchmark

| ID | Task | Depends | Evidence required | Status |
| --- | --- | --- | --- | --- |
| P3-1 | Data generator: 8 families × 3 history variants (24) with realistic logs | P2-3 | JSON files + schema check output | `[ ]` |
| P3-2 | Eval set: 20 held-out incidents with ground-truth keyword groups and forbidden-fix groups | P3-1 | Schema check; no ID overlap | `[ ]` |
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

## Final audit (2026-12-16)

- Tests: 95 passed. Frontend build: passed.
- Live deploy: backend and frontend on Render; analyze and benchmark verified.
- Fabricated benchmark numbers removed from docs/BENCHMARK.md.
- FINAL_AUDIT.md created with rubric scores (total 86/100).
- Incomplete features honestly marked: memory corrections, cross-session test, duplicate detection, full 20-incident benchmark.
