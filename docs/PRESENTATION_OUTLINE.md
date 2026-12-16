# Presentation Outline — FixMemory AI

Judging weights: Innovation 30%, Hindsight memory 25%, Technical 20%, UX 15%, Impact 10%. Every slide ties to one weight and uses real evidence.

## Slide 1 — Title (Innovation 30%)

- FixMemory AI — incident response that learns from verified fixes.
- One line: "Recalls human-verified fixes and failed fixes from Hindsight, cites every memory, blocks repeats, and measures the gain."
- Team, hackathon, live URL + repo URL.

## Slide 2 — Problem (Impact 10%)

- On-call engineers repeat diagnosis. Worse, they repeat fixes that already failed in the same environment and version.
- Generic chat assistants forget between sessions and cannot tell a verified fix from a guess.
- Impact: shorter time to resolution, fewer repeated outages, team knowledge that survives staff changes.

## Slide 3 — The learning loop (Innovation 30%, Hindsight 25%)

Show the loop as five steps:

1. **Recall** — Hindsight returns past incident records for the new incident.
2. **Reason** — Groq (`openai/gpt-oss-120b`) gets the incident plus recalled evidence and must cite memory IDs.
3. **Guardrail** — deterministic check blocks a fix that failed before in the same environment and major version.
4. **Verify** — a developer confirms the real outcome; nothing counts as success without this.
5. **Retain + Reflect** — Hindsight stores the verified record and reflects on recurring patterns.
- Version and environment compatibility: exact / compatible / mismatch / unknown.
- Separate banks: demo (`fixmemory-ai`), benchmark (`fixmemory-ai-bench`), tests (`fixmemory-ai-test`).

## Slide 4 — Hindsight integration (Hindsight memory 25%, Technical 20%)

- Retain: one feedback record = one memory item with `document_id` (`fixmemory-feedback-{id}`, `fixmemory-history-hist-01` …), string metadata, tags and schema v1 content.
- Recall: `budget=mid`, `max_tokens=4000`; applicable failed fixes are always kept in evidence (up to 2) so the guardrail can see them; per-document cap prevents one incident crowding out others.
- Reflect: structured output with `include: {"facts": {}}`; report saved and shown with source memories.
- Reliability: retain failure → pending + retry with the same `document_id`; recall failure → degraded analysis that never claims memory was used.
- Real IDs from the live run: feedback `3d2e163d-…` recalled in a new request as memory `bd272384-…`; failed NullPool memory `5f7601eb-…` recalled for a matching incident.

## Slide 5 — Architecture (Technical 20%)

- Diagram: `docs/architecture.mmd` (also in `ARCHITECTURE.md`).
- React + Vite + Tailwind dashboard → FastAPI (Python) → Hindsight Cloud + Groq + Supabase REST (SQLite fallback).
- Security: keys only on the server; logs redacted before storage/model calls; rate limiting; 1 MB body limit; security headers; CORS allow-list; safe error messages (no upstream bodies or stack traces).
- Tests: 79 non-live tests with fake Hindsight/Groq upstreams + live contract tests (real Retain/Recall/Reflect and Groq JSON).

## Slide 6 — Demo (all weights)

Use `docs/DEMO_SCRIPT.md` (5 minutes):

1. Seed history → Memory tab shows records.
2. Analyze checkout incident with memory → evidence cards with outcome and compatibility badges.
3. Submit verified feedback → synced to Hindsight.
4. New request → new memory is recalled and cited.
5. Analyze SQLAlchemy incident → failed NullPool fix appears in "Solutions to avoid".
6. Reflect → recurring patterns and lessons.
7. Benchmark tab → with vs without Hindsight table.

## Slide 7 — Real benchmark (Innovation 30%, Technical 20%)

- Method: 80 synthetic memory-training incidents seeded into the benchmark bank; 20 held-out evaluation incidents never seeded; same model, prompt, JSON schema and guardrail; memory on vs off; deterministic keyword-group scoring; one run per incident per mode.
- Show the real table from `docs/BENCHMARK.md` (root-cause match, fix relevance, quality, forbidden-fix avoidance, grounding, memory hit rate, guardrail triggers, latency, tokens).
- Limitations stated openly: synthetic data, small sample, single run, keyword scoring, higher latency with memory. Raw per-incident outputs are in `data/benchmark_results.json`.

## Slide 8 — UX and product (UX 15%)

- Dark, responsive dashboard with five views: Analyze, Incidents, Memory, Patterns, Benchmark.
- Evidence-first result: every memory shows outcome, compatibility, score, service/version/environment, and whether it was cited.
- Degraded states are visible: Hindsight missing, Groq missing, recall failure, no match, pending sync with retry.
- Human verification checkbox prevents unverified data from polluting memory. Failed outcome requires a note.

## Slide 9 — Impact, limits and next steps (Impact 10%)

- Impact: a self-improving incident playbook for small teams; failed fixes become a team-wide block list; patterns guide prevention.
- Limits: synthetic evaluation, small sample, free-tier rate limits (8,000 tokens/minute), Hindsight recall can return facts without metadata (handled as unverified), keyword scoring can miss paraphrases.
- Next steps: connect real ticketing/chat (for example Band AI) as an interface, more incident families, repeat runs with confidence intervals, team-level banks.

## Slide 10 — Links

- Live app, API health, GitHub repo, `docs/BENCHMARK.md`, `docs/HINDSIGHT_INTEGRATION.md`, `docs/evidence/`.
- Ask for questions.
