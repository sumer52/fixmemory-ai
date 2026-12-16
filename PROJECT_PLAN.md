# FixMemory AI — Project Plan

**Event:** HackWithHyderabad 4.0
**Problem statement:** AI Agents That Learn Using Hindsight
**Product:** A self-improving incident response agent for software teams
**Stack:** React, Vite, Tailwind CSS, FastAPI, Python, Hindsight Cloud, Groq, Supabase

---

## 1. One-line pitch

FixMemory AI remembers how past production incidents were really fixed. It only learns from fixes a developer has verified. It warns the agent away from fixes that already failed in the same environment and version. It shows the memory evidence behind every answer.

## 2. The real problem

When production breaks, an engineer searches old chats, tickets and runbooks. The same incidents repeat. A fix that worked on one stack can fail on another. A fix that failed last month is often suggested again by generic AI tools.

FixMemory AI keeps a team's incident memory in Hindsight and uses it on every new incident.

## 3. Why this fits the judging criteria

| Criterion | Weight | How FixMemory AI earns it | Visible evidence in the demo |
| --- | --- | --- | --- |
| Innovation | 30% | Learning loop with **human-verified** outcomes. Known-failed fixes are blocked. Version and environment aware memory. | Guardrail stops a repeated failed fix on stage |
| Hindsight memory | 25% | Memory is the product. Uses **Retain, Recall and Reflect**. Evidence is shown with memory IDs and sources. | New incident recalls earlier verified fix across a new session |
| Technical implementation | 20% | Clean API, validation, redaction, retries, degraded mode, tests, CI, real benchmark. | Benchmark table with real measured numbers |
| User experience | 15% | One clear flow: describe incident → see evidence and fix → verify outcome. Responsive dark dashboard. | 60-second demo flow |
| Real-world impact | 10% | Every on-call engineer and SRE team repeats this work. Memory gets more valuable with every verified incident. | Persistent learning across sessions |

Hackathon guidance also says: make memory the star, show a learning curve, use realistic data, and keep scope tight. This plan follows those rules.

## 4. Target user and core workflow

**Primary user:** An on-call developer or SRE who has a failing service and its logs.

**One workflow only:**

1. User submits an incident: title, description, error logs, service, language, framework, dependency, version, environment, severity.
2. Backend removes secrets from the text.
3. Backend asks **Hindsight Recall** for similar past incidents.
4. Backend ranks memory by outcome and by environment/version match.
5. Groq model writes a root-cause analysis and a fix, citing memory IDs.
6. A deterministic guardrail blocks any fix that repeats a verified-failed fix for the same environment and major version.
7. UI shows root cause, fix, alternatives, avoided failed fixes, and the exact memory sources.
8. Developer applies a fix and records a **human-verified** outcome: success, failed or partial.
9. On verified feedback, backend stores the lesson with **Hindsight Retain**.
10. **Hindsight Reflect** finds recurring patterns and lessons for the team.
11. A later analysis in a new session recalls the new memory and improves.

## 5. Scope

### In scope

- Incident analysis API and dashboard page.
- Hindsight memory client: bank setup, retain, recall, reflect.
- Structured feedback with mandatory human verification.
- Memory audit log with retry for failed Hindsight writes.
- Version and environment compatibility rules for memory.
- Guardrail against repeating failed fixes.
- Patterns page powered by Hindsight Reflect.
- Synthetic history dataset and a separate evaluation dataset.
- Real with-memory vs without-memory benchmark.
- Security basics: redaction, validation, rate limit, CORS, RLS, secrets kept server-side.
- Automated tests, CI, deployment configs, README, architecture diagram, demo script, presentation outline, submission checklist.

### Out of scope (do not build)

- User login, teams, billing, roles.
- Auto-fix or code changes in customer systems.
- Chat interface or multi-turn chatbot.
- Mobile app.
- Multi-tenant memory banks.
- Fine-tuning, vector database of our own, or a custom agent framework.
- Slack, Jira or PagerDuty integrations.
- Model training on Hindsight data.

## 6. Current environment facts (checked on 2026-12-16)

These facts shape the plan. They are not assumptions.

| Item | Status | Action |
| --- | --- | --- |
| Hindsight Cloud API key | **Valid** (live smoke passed) | Key is in `backend/.env` and must be added to Render env. Add promo code `MEMHACK1218` in Billing if not done |
| Hindsight API | Docs and OpenAPI checked | Endpoints verified: `PUT /v1/default/banks/{bank_id}`, `POST .../memories`, `POST .../memories/recall`, `POST .../reflect` |
| Groq API key | **Valid** with custom `User-Agent` | Default Python user agent is blocked (Cloudflare 1010). Always send `User-Agent: FixMemoryAI/1.0` |
| Groq model | Verified live | Default `openai/gpt-oss-120b` returns valid JSON. Fallback `qwen/qwen3-32b`. Handle malformed output |
| Supabase | New project blocked by free limit. `krmayhgoqvludrzyoxoz` fails database password auth. `ritubswqivorqvsksfex` works and has `fixmemory_*` tables with RLS | Use `ritubswqivorqvsksfex` only. Never touch existing tables |
| GitHub | Connected as `sumer52` | Create public repo `fixmemory-ai` |
| Render | Connected, workspace "My Workspace" | Deploy FastAPI backend as free web service |
| Vercel | Connection returned "Not authorized" | Retry later. If still broken, ship `frontend/vercel.json` and deploy by dashboard |
| Band AI desktop | Required by problem statement | Install and use in demo/content. Add to submission checklist |

No benchmark result, memory or API response may be invented while keys are missing. Those items stay **blocked** until a live run exists.

## 7. Phases, deliverables and acceptance criteria

A phase is done only when **every** acceptance criterion has checked evidence. Evidence is a command output, test report, URL, screenshot or saved real response — not an opinion.

### Phase 0 — Setup and live capability checks

**Goal:** Confirm every external service works before writing core logic.

**Deliverables**
- Folder structure, env templates, `.gitignore`.
- Hindsight Cloud account, bank and API key.
- Valid Groq API key.
- Supabase tables with `fixmemory_` prefix and RLS enabled.
- Live smoke check of Hindsight and Groq.

**Acceptance criteria**
- [ ] `GET /api/health` style script reaches Hindsight with the key and can create/read a test bank. Saved output shows HTTP 200.
- [ ] A real Hindsight retain + recall round trip returns the retained fact. Saved output shows the memory ID.
- [ ] Groq model list call returns HTTP 200 and the chosen model ID exists.
- [ ] One Groq JSON-mode call returns valid JSON and token usage.
- [ ] Supabase migration applied. Table list shows all `fixmemory_*` tables. RLS is enabled on each.
- [ ] No secret appears in the repo (`git grep` for key prefixes returns nothing).

**Gate:** If Hindsight key is still missing, Phase 1 code may be written with mocked tests, but **live memory verification blocks Phases 1, 3 and 6 sign-off**.

### Phase 1 — Memory layer (Hindsight client)

**Goal:** Build and verify the memory layer before anything else.

**Deliverables**
- `HindsightClient`: `ensure_bank`, `retain`, `recall`, `reflect`, health probe.
- Error types with safe messages and retry for 429/5xx/timeouts.
- Contract tests with mocked HTTP transport.
- Opt-in live tests (marked `live`) against a separate test bank.

**Acceptance criteria**
- [ ] Retain request matches the official schema: `items[{content, context, timestamp, metadata, tags, document_id, observation_scopes}]`; `async: false` for feedback writes so memory is recallable at once.
- [ ] Metadata values are sent as strings; `document_id` makes retry idempotent.
- [ ] Recall parses `results[]` with `id, text, type, context, metadata, tags, mentioned_at, scores`.
- [ ] Reflect parses `text`, `structured_output`, `structured_output_error`, `based_on.memories`, `usage`.
- [ ] Missing key raises a clear "not configured" state; callers get a degraded result, not a crash.
- [ ] Mocked tests pass for success, 401, 404, 429, 500, timeout and malformed response.
- [ ] Live test passes: retain one feedback record, recall it in a **new client instance**, and get the same fact. Evidence saved in `docs/evidence/`.
- [ ] Reflect live test returns a structured pattern report or a clear, non-fabricated fallback.

**Gate:** Live retain-recall across two clients is the core proof. Do not start Phase 2 frontend work before this passes.

### Phase 2 — Backend intelligence and API

**Goal:** Complete backend workflow before any frontend work.

**Deliverables**
- Redaction module; Pydantic request/response models; config; storage adapter (Supabase + SQLite for tests).
- Analysis service: recall → compatibility ranking → Groq analysis → guardrail → saved result.
- Feedback service: human verification required; retain success/failed lesson; pending-sync retry.
- Patterns service: Reflect with JSON schema; latest report saved.
- FastAPI routes, error format, rate limit, CORS, security headers.
- Tests: unit, integration with fake upstreams, API validation.

**Acceptance criteria**
- [ ] Incident validation rejects empty incident, bad environment/severity, oversize logs, and missing human verification.
- [ ] Secrets (API keys, JWTs, passwords, connection-string passwords, emails, bearer tokens) are redacted before storage, logs, Groq and Hindsight. Unit tests cover each pattern.
- [ ] Analysis returns: root cause with confidence, recommended fix with steps and verification, alternatives, avoided solutions, evidence list with memory ID/type/score/outcome/compat, guardrail info, mode, timings, warnings.
- [ ] Every cited memory ID exists in the recalled evidence. Invalid citations are removed.
- [ ] Recall failure or missing key returns a degraded analysis with a clear warning and `mode` showing memory was not used. The request does not crash.
- [ ] Groq failure returns a safe 502 error. No stack trace or upstream body leaks.
- [ ] Feedback with `verified=false` is rejected with 422.
- [ ] Verified feedback creates a Retain call with outcome, root cause, solution, steps, version, environment and service in metadata.
- [ ] If Retain fails, feedback is saved with `hindsight_synced=false`, an error message, and a retry endpoint that later succeeds.
- [ ] Guardrail test: a generated fix that copies a verified-failed fix from the same environment and major version is blocked and reported in `avoided_solutions`.
- [ ] Version test: a failed fix from a different major version is shown as a caution/version note and is not hard-blocked.
- [ ] Patterns endpoint calls Reflect and returns structured patterns, lessons and source memories. Missing key gives 503 with clear message.
- [ ] Rate limit returns 429 after the configured limit.
- [ ] All backend tests pass in one command; saved output included as evidence.

### Phase 3 — Synthetic data and real benchmark

**Goal:** Prove improvement with real measured numbers.

**Deliverables**
- `scripts/generate_incidents.py` producing:
  - `data/synthetic_incidents.json`: 24 history incidents = 8 incident families × 3 variants. Includes verified-success and verified-failed records, with version and environment differences.
  - `data/evaluation_incidents.json`: 12 held-out incidents with ground truth and forbidden-fix hints. Evaluation incidents are never seeded as memory.
- Seed script: idempotent retain of history into a dedicated benchmark bank.
- Benchmark runner (`scripts/run_benchmark.py`): same model, same prompt, same schema; only difference is Hindsight memory on or off.
- `docs/BENCHMARK.md` generated from a real run, with run metadata.

**Acceptance criteria**
- [ ] Datasets pass a schema check. Eval IDs and history IDs do not overlap. Every eval item has root-cause keyword groups, fix keyword groups and a family label.
- [ ] At least 4 eval incidents include a same-environment, same-major-version verified-failed fix in history, so forbidden-fix avoidance can be measured.
- [ ] Benchmark seeds history with real Retain calls and records the count and token usage.
- [ ] Benchmark runs every eval incident twice: memory on and memory off. It stores raw per-incident outputs, latency and tokens.
- [ ] Metrics are computed by code from outputs. No number is typed by hand.
- [ ] Report includes: sample size, model, date, history count, per-metric with/without values, absolute delta, latency, and limitations.
- [ ] Report explicitly says the data is synthetic and that the sample is small.
- [ ] Without a valid key, the runner exits with a clear "blocked" status and writes **no** result file. A "not measured" report is allowed; invented numbers are not.

### Phase 4 — Frontend dashboard

**Goal:** A professional, responsive UI that makes memory visible.

**Deliverables**
- React + Vite + Tailwind app with five views: Analyze, Incidents, Memory, Patterns, Benchmark.
- API client with timeouts and safe error display.
- Loading, empty, error and "not configured" states.

**Acceptance criteria**
- [ ] Analyze form accepts all incident fields, validates required fields, has sample incident loader, and shows sanitized incident before analysis.
- [ ] Result view shows root cause, confidence, recommended fix steps, commands, verification, alternatives and avoided failed fixes.
- [ ] Memory evidence cards show memory ID, fact text, outcome badge, compatibility badge (exact / compatible / mismatch / unknown), score and metadata.
- [ ] Feedback form requires a checked "I verified this outcome" box; shows success, failed, partial; shows sync status and a retry button when sync is pending.
- [ ] Memory view lists audit events and stats. Patterns view shows Reflect output and sources with a loading state. Benchmark view shows the latest real report and a run control.
- [ ] Header shows Hindsight, Groq and storage status from `/api/config`.
- [ ] No API key or secret appears in frontend source or network responses.
- [ ] Layout works at 375px, 768px and 1440px widths without horizontal scroll.
- [ ] Build succeeds (`npm run build`). Manual screenshots of each view saved in `docs/evidence/`.
- [ ] UI never claims Hindsight was used when the API reports memory was not used.

### Phase 5 — Hardening and QA

**Goal:** Make failures safe and the repo clean.

**Deliverables**
- CI workflow: backend tests and frontend build.
- Security review notes and final test run.
- README and all docs updated with real links and real results.

**Acceptance criteria**
- [ ] CI is green on GitHub.
- [ ] No `.env`, database file, key or private incident text is committed. `git status` and `git ls-files` checks saved.
- [ ] Server logs contain no raw secrets. Error responses contain no stack traces.
- [ ] CORS allows only configured origins and the project's Vercel domain.
- [ ] Brief load check: 10 sequential analyze calls do not error or leak memory.
- [ ] README setup steps work from a clean clone with the documented env template.

### Phase 6 — Deployment and submission

**Goal:** Live links and complete hackathon deliverables.

**Deliverables**
- Public GitHub repo `sumer52/fixmemory-ai`.
- Render backend with env vars; live API URL and `/api/health` output.
- Vercel frontend with `VITE_API_BASE_URL` pointing to Render; live URL.
- Supabase tables in use by the live backend.
- `docs/HINDSIGHT_INTEGRATION.md`, `docs/BENCHMARK.md`, `docs/DEMO_SCRIPT.md`, `docs/PRESENTATION_OUTLINE.md`, `docs/SUBMISSION_CHECKLIST.md`, `docs/COMPLETION_CHECKLIST.md`, architecture diagram.
- Demo video, article, social posts, Band AI usage as required by the content guide.

**Acceptance criteria**
- [ ] Live backend health shows Hindsight configured and storage `supabase`.
- [ ] Live demo flow passes on the deployed URLs: seed → analyze incident A → verify success → analyze similar incident B in a fresh browser session → B cites A's memory.
- [ ] Live patterns reflect returns at least one pattern and its sources.
- [ ] Live benchmark (if keys present) finishes and the UI shows the real numbers.
- [ ] Cleanup: demo memory shows only intended records; benchmark bank is separate.
- [ ] Every item in `docs/SUBMISSION_CHECKLIST.md` is checked with evidence.
- [ ] Every deliverable from the original request exists and is linked from README.

## 8. Timebox plan (relative hours)

Use this order if time is short. Never skip a gate; cut scope instead.

| Block | Hours | Work | Must-have output |
| --- | --- | --- | --- |
| 1 | 0–2 | Phase 0: keys, accounts, Supabase schema, folder structure | Live key checks |
| 2 | 2–6 | Phase 1: Hindsight client + tests + live retain/recall/reflect | Memory proof |
| 3 | 6–12 | Phase 2: backend analysis, feedback, guardrail, patterns, API | Backend tests green |
| 4 | 12–15 | Phase 3: data generator + benchmark runner + real run | Real benchmark report |
| 5 | 15–21 | Phase 4: frontend dashboard | Working UI on live API |
| 6 | 21–24 | Phase 5–6: hardening, deploy, docs, demo video | Submission complete |

If keys are delayed: build mock-tested backend and frontend; run live phases the moment keys arrive. Never fake live evidence.

## 9. Risks and mitigations

| Risk | Effect | Mitigation |
| --- | --- | --- |
| Hindsight key not available | No real memory, benchmark or learning demo | Build with mocks and degraded mode; user adds key in `.env` and Render; live tests are opt-in |
| Invalid Groq key (already seen) | Analysis and benchmark fail | Validate key in Phase 0; clear 502 message; user adds valid key |
| Groq function-calling or JSON errors | Broken analysis | Use JSON mode plus strict parser, one repair retry, schema checks. Problem statement warns about tool-call errors |
| Hindsight slow or rate limited | Slow analysis | `budget: mid`, `max_tokens` cap, timeout, one retry, degraded mode on recall failure |
| Render free tier cold start | First request slow | Loading state in UI; warm call before demo |
| Supabase free project limit | Cannot create dedicated project | Use existing project with `fixmemory_` prefix and RLS. Do not alter other tables |
| Vercel connection unauthorized | No live frontend | Ship `vercel.json`; retry connection; manual import by user if needed |
| Small benchmark sample | Weak claims | Report sample size and limits honestly; show per-incident table and raw outputs |
| Secret leak in logs or repo | Disqualification and harm | Redaction before storage/LLM, `.gitignore`, server-only keys, key scan before commit |
| Spending Hindsight credits | Agent stops | Use `MEMHACK1218` credits; seed 24 items once; benchmark uses dedicated bank and small calls |

## 10. Global definition of done

A task is done only when:

1. The code exists and follows `AGENTS.md`.
2. The smallest relevant check passes and its output is recorded.
3. No placeholder, fake response or hard-coded benchmark number exists in a core path.
4. Docs that describe the feature match the code.
5. A human can repeat the check from the README.
