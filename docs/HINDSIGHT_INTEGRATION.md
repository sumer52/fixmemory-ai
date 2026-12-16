# Hindsight Integration — How FixMemory AI Remembers

FixMemory AI uses Hindsight Cloud as its memory layer. The language model does not remember anything by itself. Every reusable fact comes from a human-verified incident record stored in Hindsight, and every stored record came from a developer who checked the real outcome.

This document explains what is sent to Hindsight, how recalled records become evidence, how failed fixes stay blocked, and what was verified with real calls. No keys appear in this file.

## 1. Banks

| Bank ID | Purpose | Data |
| --- | --- | --- |
| `fixmemory-ai` | Demo and live application memory | Seeded synthetic history (80 incidents) + verified feedback from real use |
| `fixmemory-ai-bench` | Controlled benchmark only | Seeded synthetic history (80 incidents); never mixed with demo feedback |
| `fixmemory-ai-test` | Live contract tests only | Throwaway records with unique document IDs |

`PUT /v1/default/banks/{bank_id}` creates or updates the bank once per process. The bank is the memory namespace. The benchmark uses a separate bank so feedback stored during a demo cannot leak into the evaluation.

## 2. The three Hindsight operations

Base URL: `https://api.hindsight.vectorize.io`. Auth: `Authorization: Bearer hsk_...`.

### 2.1 Retain (write a verified learning)

`POST /v1/default/banks/{bank_id}/memories` with `async: false`.

One feedback record becomes one Hindsight item with a stable `document_id`:

- Demo feedback: `fixmemory-feedback-{feedback_id}`
- Seeded history: `fixmemory-history-{incident_id}` (for example `fixmemory-history-hist-01`)
- Specifically, `fixmemory-history-hist-01`, `fixmemory-history-hist-02`, ... are the seeded document IDs. Re-seeding updates the same memories instead of creating duplicates.

Each item carries:

- `content`: a plain-text record with incident, stack, environment, version, verified root cause, solution title, solution summary, solution steps, outcome line, developer notes and lesson.
- `context`: `"verified incident resolution record"`.
- `document_id` as above.
- `tags`: `fixmemory`, `outcome:verified_success` / `outcome:verified_failed` / `outcome:partial`, `env:{environment}`, `service:{service}`.
- `observation_scopes`: `"shared"`.
- `metadata`: all values are strings (Hindsight drops null values). Important keys: `source`, `schema_version`, `incident_id`, `feedback_id`, `service`, `language`, `framework`, `dependency`, `version`, `environment`, `severity`, `outcome`, `root_cause`, `root_cause_category`, `solution_title`, `solution_summary`, `solution_steps`, `failure_notes`, `lesson`, `recorded_at`.

Only human-verified feedback reaches Retain. The API rejects feedback without `verified=true` (HTTP 422). A failed fix is stored too, with `outcome=verified_failed` and `failure_notes`, because the agent must know what not to repeat.

Retain failure is never lost: feedback is saved in Supabase first, marked `hindsight_synced=false`, an audit event is written with status `pending`, and `POST /api/feedback/{feedback_id}/retry` retries the same `document_id` (idempotent).

### 2.2 Recall (read memory for a new incident)

`POST /v1/default/banks/{bank_id}/memories/recall` with body:

```json
{
  "query": "<incident title, description, stack, environment, error text>",
  "budget": "mid",
  "max_tokens": 4000
}
```

Live behavior observed: recall returns many results (85–91 in the demo bank after seeding and feedback), including world facts, experience facts and observations. Not every result has the same metadata. FixMemory handles this explicitly:

1. **Outcome normalization**: `metadata.outcome` → `verified_success`, `verified_failed`, `partial`, or `unverified` when missing or unknown.
2. **Compatibility**: compare incident environment and major version with memory metadata:
   - `exact` = same environment and same major version
   - `compatible` = same environment or same major version
   - `mismatch` = both differ
   - `unknown` = missing metadata on one side
3. **Ranking**: success exact → success compatible → failed exact → other success → partial/unverified → other failed.
4. **Selection** (max `MAX_EVIDENCE`, default 6): applicable `verified_failed` memories with `exact` or `compatible` fit are always kept (up to 2), so the guardrail can see them even when many success facts rank higher. Remaining slots are filled by rank with a soft cap of 2 facts per document, so one incident cannot crowd out other sources.

Live proof (2026-12-16, `fixmemory-ai` bank):

- After feedback on a checkout-api incident was stored, a similar incident in a new HTTP request recalled the new memory with `outcome=verified_success`, `compat=exact` and the same `feedback_id` (memory IDs `726fb8f0-8b95-4542-8ad6-67cbd51271e7`, `dde15e2c-947d-4367-8cf0-49209440e652`; feedback `3d2e163d-e828-4fff-af92-4460c6ad0878`, `81030d3d-b892-4316-b1d4-48c21ce73342`).
- For a catalog-api SQLAlchemy production incident, recall returned the verified-failed NullPool memory (`5f7601eb-f877-4b55-a9e9-ec0d5e2e297e`, `outcome=verified_failed`, `compat=exact`) as the top hit. It was kept in the evidence even with success facts present, and the answer recommended async session lifecycle management instead.
- The full transcript is in `docs/evidence/live-e2e-20261216.txt`.

### 2.3 Reflect (find recurring patterns)

`POST /v1/default/banks/{bank_id}/reflect` with `budget`, optional focus text, `include: {"facts": {}}` (an object — this exact shape was verified live), and a JSON `response_schema` describing `summary`, `recurring_patterns[]`, `lessons[]`, `risky_fixes[]`.

FixMemory parses `structured_output` when present, falls back to raw `text` with a warning, and stores `based_on.memories` as source memories. The pattern report is saved in `fixmemory_pattern_reports` and shown in the Patterns view.

Live proof: Reflect on the demo bank returned 3–4 recurring patterns, 5–6 lessons and 226 source memories, with structured output available. Example patterns found: failure to release connections on error paths, lazy-loading/session scope problems, and pool misconfiguration such as NullPool attempts.

## 3. Guardrail: blocking repeated failed fixes

Instructions to the model are not enough, so the guardrail is deterministic code (`backend/app/services/guardrail.py`):

1. Collect `verified_failed` memories from the recalled evidence.
2. For each candidate fix (recommended and alternatives), compare meaningful tokens with the failed fix's solution text.
3. Block when compatibility is `exact` and token containment is at least 0.55 with at least 4 shared tokens.
4. Remove the blocked fix. Promote an alternative fix if one exists; otherwise withhold the recommendation and explain why.
5. Record `avoided_solutions` with the memory ID so the UI can show "Solutions to avoid".

Live proof: for the catalog-api incident, the model's output did not repeat NullPool (the failed memory was present and listed in `avoided_solutions` with the reason). Unit tests cover the case where the model does propose the failed fix and it is blocked or withheld (`backend/tests/test_guardrail.py`).

## 4. Citations and grounding

The model receives each evidence record as `[MEM n] id=<memory id> ...` and must return `cited_memory_ids`. The backend keeps only IDs that exist in the recalled evidence. The benchmark reports `grounded_citation_rate`: every cited ID must exist and at least one ID must be cited when evidence exists.

## 5. Degraded modes

| Situation | Behavior |
| --- | --- |
| `use_memory=false` | `mode=without_hindsight`; no recall call; model answers from the incident only (benchmark baseline) |
| Hindsight key missing | `mode=hindsight_unavailable`; warning shown; feedback saved as pending for later retry; Reflect returns 503 with a safe message |
| Recall fails (timeout/5xx) | Analysis continues without memory evidence; `mode=hindsight_unavailable`; warning shown; never claims memory was used |
| Recall returns no usable evidence | `mode=hindsight_no_match`; model answers without evidence and is told not to cite any ID |

Upstream error bodies are never returned to users. Hindsight errors become a generic message plus status; Groq errors map to safe messages (401/429/5xx categories). Tests assert that upstream error text does not appear in responses.

## 6. Rate limits and reliability

Groq's free tier allows 8,000 tokens per minute for every model. The Groq client reads `retry-after` / `x-ratelimit-reset-tokens` headers on HTTP 429 and retries with capped waits (up to 3 rate-limit retries), then raises a safe error. Prompts were trimmed (evidence text capped, logs truncated at 3,500 characters, `MAX_EVIDENCE=6`) so one analysis fits the free-tier budget. Hindsight calls retry on 429/5xx/timeout (2 retries) and never retry 4xx business errors.

## 7. Synthetic history vs held-out evaluation

- History dataset: `data/synthetic_incidents.json` — 80 incidents (8 families × 3 variants, 16 verified successes, 8 verified failures). This is the only dataset seeded into memory.
- Evaluation dataset: `data/evaluation_incidents.json` — 12 incidents with keyword-group ground truth and 7 failed-fix cases. Never seeded. Used only by the benchmark.
- The generator checks schema and that the two ID sets do not overlap (`scripts/generate_incidents.py`).
