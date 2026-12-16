# FixMemory AI — Testing Strategy

No app code exists yet. This document defines how each layer will be tested and what counts as proof.

---

## 1. Principles

1. **Default tests never touch the network.** They use fake Hindsight and Groq HTTP transports and a temporary SQLite database.
2. **Live tests are separate and opt-in.** They are marked `live`, need real keys, and use test/benchmark banks only.
3. **Mocked is not live.** A passing mocked test proves request shape, parsing and logic. Only a live test proves the service works.
4. **Tests check behavior, not implementation details.** Assert request bodies, status codes, saved records and outputs.
5. **No test may hide a failure.** Do not weaken checks or skip failing tests to get green.
6. **Benchmark numbers come only from real evaluation runs.** Scoring code is unit-tested; results are never fixtures.

## 2. Test levels

| Level | Scope | Tools | Network | When |
| --- | --- | --- | --- | --- |
| Unit | Redaction, compatibility rules, evidence ranking, guardrail, scoring, prompt building | pytest | No | Every change |
| Contract (mocked) | `HindsightClient`, `GroqClient` request/response shape and error mapping | pytest + `httpx.MockTransport` | No | Every change |
| Integration | FastAPI routes + services + SQLite + fake upstreams | `fastapi.testclient.TestClient` | No | Every phase |
| Live contract | Real Hindsight retain/recall/reflect; real Groq JSON call | pytest `-m live` | Yes | Phase 0, 1, 3, 6 |
| End-to-end manual | Live UI + live API learning loop | checklist in `TASKS.md` | Yes | Phase 4–6 |
| CI | Non-live tests + frontend build | GitHub Actions | No | Every push |

## 3. Planned test layout

```
backend/tests/
  conftest.py                 # app factory with tmp SQLite, fake Hindsight/Groq transports, sample incidents
  test_security.py            # redaction patterns, truncation, redacted_count
  test_hindsight_client.py    # request shapes, parsing, retries, errors, not-configured state
  test_groq_client.py         # JSON mode call, usage, 401/429/500, invalid JSON repair
  test_evidence.py            # outcome parse, compatibility matrix, ranking, max evidence
  test_guardrail.py           # exact failed-fix block, non-exact caution, promote, withhold
  test_analysis_service.py    # full pipeline with fake upstreams, citations filter, degraded modes
  test_feedback.py            # human verification gate, success/failed retain payload, retry sync
  test_patterns.py            # reflect schema, structured output, missing-key 503
  test_api.py                 # validation 422, 404, 429, error shape, no secret leakage
  test_storage.py             # SQLite CRUD; Supabase adapter request shape (mocked)
  test_benchmark.py           # dataset schema, scoring with fixed outputs, blocked run without keys
  test_redaction_e2e.py       # secret in logs never reaches fake Groq/Hindsight payloads
  live/test_live_memory.py    # marked live; retain + recall in new client; reflect
  live/test_live_groq.py      # marked live; model exists; JSON output valid
  fixtures/                   # small fixed incidents and fake responses
```

Frontend checks: `npm run build` is required. Optional Vitest tests only for pure helpers (for example compatibility badge text), not for every component.

## 4. What each critical behavior needs

| Behavior | Test type | Pass condition |
| --- | --- | --- |
| Secret redaction | Unit + integration | Fake Groq and Hindsight payloads contain no test secret values; `redacted_count > 0` |
| Input validation | Integration | Empty incident, bad enum, oversize logs, missing title → 422 with error shape |
| Human gate | Integration | `verified=false` or missing → 422; no Retain call made |
| Recall parsing | Contract | Body has `query`, `budget`, `max_tokens`; no `tags` filter; results mapped with scores |
| Retain idempotency | Contract + integration | `document_id` = `fixmemory-feedback-{id}`; retry after failure sends the same ID |
| Retain failure recovery | Integration | Feedback stored `hindsight_synced=false`; event logged; retry updates to true |
| Recall failure | Integration | Analysis still returns; `mode=hindsight_unavailable` or warning present; `memory_used=false` |
| Missing Hindsight key | Integration | No HTTP call to Hindsight; degraded analysis; `/api/patterns/reflect` returns 503 |
| Citation check | Unit + integration | Unknown memory IDs removed from `cited_memory_ids` |
| Compatibility | Unit | Matrix covers same/different env × same/different major × missing fields |
| Guardrail block | Unit + integration | Recommended fix copying exact-match failed fix is moved to `avoided_solutions` |
| Guardrail non-block | Unit | Same failed fix from another major version stays as caution, not blocked |
| Guardrail withhold | Unit | All candidates blocked → `recommended_fix=null`, `withheld=true` |
| Groq invalid JSON | Integration | One repair attempt; if still bad → 502 safe error |
| Error safety | Integration | 500/502/503 bodies contain no stack trace, key prefix or upstream raw body |
| Rate limit | Integration | Requests over limit → 429 |
| Patterns | Integration | Reflect request includes `include.facts={}` and `response_schema`; `based_on` sources returned |
| Benchmark scoring | Unit | Fixed sample outputs give exact expected scores and deltas |
| Benchmark blocked | Unit | Without keys, exits blocked and writes no metric values |
| Dataset separation | Unit | Eval IDs disjoint from history IDs; all required ground-truth fields present |

## 5. Failure injection matrix

Every upstream client must pass these cases with mocked transport:

| Case | Hindsight client | Groq client |
| --- | --- | --- |
| 200 valid | Parse and return | Parse JSON and usage |
| 200 malformed body | Raise safe parse error | Try one repair, then fail safely |
| 400 / 422 | No retry, safe error | No retry, safe error |
| 401 / 402 | No retry, safe error naming the problem | No retry, safe error naming the problem |
| 404 bank missing | Client creates bank once, then retries once; else safe error | n/a |
| 429 | Retry up to 2 with backoff, then safe error | Retry once, then safe error |
| 5xx | Retry up to 2, then safe error | Retry once, then safe error |
| Timeout / connect error | Retry up to 2, then safe error | Retry once, then safe error |
| Missing key | "Not configured" state, no request | "Not configured" state, 502 on use |

## 6. Live tests (opt-in)

Run only when keys exist. Use `HINDSIGHT_TEST_BANK_ID=fixmemory-ai-test` (separate from demo and benchmark banks).

**Live memory test (`live/test_live_memory.py`)**

1. Ensure the test bank.
2. Retain one synthetic record with a unique `document_id` and metadata.
3. Create a **new** client instance and recall it with a related query.
4. Assert at least one result has the expected metadata `feedback_id` and `outcome=verified_success`.
5. Reflect on the bank with a small schema and assert `text` is non-empty and `usage` exists.
6. Save the real output to `docs/evidence/live-memory-<date>.txt`.

Cleanup is manual. The test bank is not the demo bank.

**Live Groq test (`live/test_live_groq.py`)**

1. Call the models endpoint; assert the configured model ID is present.
2. Send one small JSON-mode request; assert parsed JSON and `usage.total_tokens > 0`.
3. Save output to `docs/evidence/live-groq-<date>.txt`.

**Live benchmark (Phase 3)**

1. Seed 24 history records into `fixmemory-ai-bench` (idempotent by `document_id`).
2. Run 12 eval incidents in both modes.
3. Save raw outputs and report. The report must show the actual model, date, counts and token usage.

## 7. Gate checks per phase

| Phase | Command / check | Gate |
| --- | --- | --- |
| 0 | Live smoke scripts + Supabase table list | Hindsight and Groq return real 200; `fixmemory_*` tables exist |
| 1 | `pytest -m "not live"` then `pytest -m live -k memory` | Mocked client tests pass; live retain → recall in new client passes |
| 2 | `pytest -m "not live"` | All integration tests pass; error shape and no-leak tests pass |
| 3 | `pytest -m "not live" -k benchmark` then real run | Scoring tests pass; real report saved with per-incident outputs |
| 4 | `npm run build` + manual UI checklist | Build clean; all views shown on live API; screenshots saved |
| 5 | CI run + secret scan + 10-call check | CI green; no secret found; no errors |
| 6 | Live end-to-end checklist in `TASKS.md` P6-6..P6-9 | New session recalls new memory; guardrail and Reflect shown live |

## 8. Test data rules

- Test fixtures are small and synthetic. Never use real customer logs.
- Include secret-like strings only in redaction tests. They must be fake values that cannot work.
- Fixed IDs and timestamps make outputs stable.
- Eval ground truth files are read-only inputs to the benchmark. Tests assert the files meet schema and do not overlap history IDs.
- Never copy live benchmark output into a fixture and present it as a new result.

## 9. Coverage and quality targets

- Target: at least 80% line coverage for `backend/app/services/` and `security.py` (pytest-cov). This is a guide, not a reason to write weak tests.
- Every bug fix adds or updates a test that failed before the fix.
- Flaky tests are fixed or removed with a note. No retries to hide flakiness.
- CI must pass before a phase is marked done.

## 10. Reporting results

In `TASKS.md` and the final report, write only what was observed:

- Command run and pass/fail counts.
- Which tests were mocked and which were live.
- What could not be run and why (for example: "live Hindsight tests skipped: `HINDSIGHT_API_KEY` not set").
- Link to saved evidence under `docs/evidence/`.
