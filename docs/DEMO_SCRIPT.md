# Demo Script — FixMemory AI (about 5 minutes)

This is the timed script for the live demo. All URLs and numbers below are from a real local run on 2026-12-16. The live deployment URLs are in the README.

## Before you start

1. Backend running with real keys (`backend/.env`): `HINDSIGHT_API_KEY`, `GROQ_API_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`.
2. Frontend running with `VITE_API_BASE_URL` pointing at the backend.
3. Demo bank seeded once: on the Memory tab, click **Seed 24 history incidents** (or `POST /api/memory/seed`). Wait until it finishes (about 30–60 seconds).
4. Groq free tier allows 8,000 tokens per minute. If an analysis pauses for 20–30 seconds, the client is retrying a rate limit. Do not click twice.
5. Have the Memory tab open once before the demo so stats are visible.

## 0:00–0:25 — Problem and promise

**Say:** "On-call engineers repeat the same fixes, and sometimes repeat the same failed fixes. FixMemory AI remembers only human-verified outcomes. It recalls them from Hindsight, cites every memory, blocks repeated failed fixes, and measures the gain."

**Show:** Analyze tab. Point at the status pills: API connected, Hindsight connected, Groq connected, storage Supabase.

## 0:25–0:50 — Memory bank

**Show:** Memory tab. Point at Verified successes, Verified failures, Memory events. Open one event to show the stored record.

**Say:** "Each memory is one verified incident record: service, framework, version, environment, root cause, fix, steps, outcome and lesson. Feedback is saved in Supabase first, then stored in Hindsight with Retain. If Hindsight fails, it shows pending and can be retried."

## 0:50–1:50 — Analyze with memory

**Show:** Analyze tab → **Load a sample incident** → `pg_pool_exhaustion · Checkout API database timeouts during coupon retries (failed-fix case)` → **Analyze incident**.

**Say:** "One request does: recall from Hindsight, send the incident plus recalled evidence to Groq, validate citations, then run the guardrail."

**Point out in the result:**
- Mode badge: "Hindsight memory used".
- Root cause and confidence.
- Recommended fix with steps and commands.
- "Memory sources from Hindsight" cards: outcome badge, compatibility badge (Exact match), score, service, version, and "Cited in answer".
- "Solutions to avoid" box with the failed fix from the same environment and version.

## 1:50–2:20 — Human-verified feedback

**Show:** Feedback form below the result. Choose **Worked**, tick "I checked this outcome myself", click **Store verified fix in memory**.

**Say:** "Nothing is stored as a success without this checkbox. The record is written to Supabase and retained in Hindsight."

**Show:** Green banner "Saved to Hindsight memory", and the feedback row in the Incidents tab marked "Synced to Hindsight".

## 2:20–3:00 — Learning across sessions

**Show:** Analyze tab → Load `pg_pool_exhaustion · Checkout API database timeouts during coupon retries` again (a new sample, no feedback yet) → **Analyze incident**.

**Say:** "This is a new request. The new feedback memory is already recalled as exact evidence and cited in the answer."

**Show:** Evidence cards whose memory IDs come from the feedback just submitted. Real example from the local run: feedback `3d2e163d-e828-4fff-af92-4460c6ad0878` → recalled memory `bd272384-fa20-4c84-b9eb-2f65eac076ce` and others.

## 3:00–3:30 — Guardrail on a failed fix

**Show:** Analyze tab → Load `sqlalchemy_async_session · Catalog API QueuePool timeouts on product listing (failed-fix case)` → **Analyze incident**.

**Say:** "Here a NullPool fix failed before in this exact environment and major version. The verified-failed memory is in the evidence, it appears in 'Solutions to avoid', and the recommended fix uses proper async session lifecycle instead."

If the model does propose the failed fix, the red guardrail banner appears and the fix is removed or withheld. Real example: memory `5f7601eb-f877-4b55-a9e9-ec0d5e2e297e`, `verified_failed`, `compat=exact`.

## 3:30–4:00 — Patterns with Hindsight Reflect

**Show:** Patterns tab → optional focus "database connection pool incidents" → **Run Hindsight Reflect**.

**Say:** "Reflect does not call the language model. It reads the learned memories and returns recurring patterns, lessons and risky fixes. This run used 226 source memories and found failure to release connections on error paths, session scope problems, and pool misconfiguration."

## 4:00–4:35 — Measured benchmark

**Show:** Benchmark tab. Show the comparison table (with Hindsight vs without Hindsight) and the per-incident table. Open `docs/BENCHMARK.md` if needed.

**Say:** "Same model, same prompt, same guardrail. The only difference is recalled evidence. Scoring is deterministic keyword matching against held-out ground truth. The full report and raw outputs are in the repo."

## 4:35–5:00 — Close

**Say:** "Memory layer first, then backend, then UI. Unit and API tests run with fake upstreams; live tests check the real Hindsight contract. Secrets stay on the server, logs are redacted before storage or model calls. The repo has the architecture, deployment config and this script."

## Fallbacks

- **API unreachable:** show the red banner, check the backend URL, then use the Incidents/Benchmark tabs which read stored Supabase data.
- **Groq 429:** say "The client is waiting for the rate-limit window and retrying." Wait; do not resubmit.
- **Hindsight down:** analysis continues without memory and the UI shows "Hindsight unavailable". Do not claim memory was used.
- **No live network:** use the saved evidence files in `docs/evidence/` and `docs/BENCHMARK.md`.
