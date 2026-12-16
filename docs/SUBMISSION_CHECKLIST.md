# Submission Checklist — HackWithHyderabad 4.0

Mark an item done only when there is evidence (link, file or command output). Items marked **user action** need the account owner.

## Core deliverables

- [ ] Working application with live links — see README for Render API URL and Vercel app URL
- [ ] Clean public GitHub repository `sumer52/fixmemory-ai`
- [ ] README with setup, architecture, live links and real benchmark numbers
- [ ] Architecture diagram — `docs/architecture.mmd` and `ARCHITECTURE.md`
- [ ] Hindsight integration explanation with real memory IDs — `docs/HINDSIGHT_INTEGRATION.md`
- [ ] Real benchmark report generated from a live run — `docs/BENCHMARK.md` and `data/benchmark_results.json`
- [ ] Deployment configuration — `render.yaml`, `frontend/vercel.json`, `backend/Dockerfile`, `supabase/migrations/0001_init.sql`, `.env.example` files
- [ ] Demo script — `docs/DEMO_SCRIPT.md`
- [ ] Presentation outline — `docs/PRESENTATION_OUTLINE.md`
- [ ] Automated tests — `.github/workflows/ci.yml` (backend tests, frontend build, secret scan)

## Local verification evidence

- [x] Live smoke (Hindsight + Groq): `docs/evidence/live-smoke-20261216.txt`
- [x] Live pytest (`pytest -m live`, real Hindsight and Groq): `docs/evidence/live-pytest-20261216.txt`
- [x] Live end-to-end loop against running API + Supabase: `docs/evidence/live-e2e-20261216.txt`
- [x] Non-live test suite (mocked upstreams): 79 tests pass
- [x] Frontend production build: `npm run build` passes
- [ ] Real full benchmark (20 evaluation incidents, with and without Hindsight): `docs/BENCHMARK.md`, `data/benchmark_results.json`

## Submission tasks (user action)

- [ ] Add Hindsight promo code `MEMHACK1218` in Hindsight Billing ($50 credits)
- [ ] Install and use Band AI desktop as required by the event; show it in the demo or submission note
- [ ] Record the demo video (use `docs/DEMO_SCRIPT.md`, keep under 5 minutes)
- [ ] Publish the article and social posts if the event content guide requires them
- [ ] Submit the repo URL, live URLs and video link in the hackathon form

## Safety checks before submission

- [ ] No real `.env` file, API key or service key in the repository (`git ls-files`, `git grep`)
- [ ] No secrets in the frontend bundle
- [ ] Supabase tables are `fixmemory_*` only, with RLS enabled and no public policies
- [ ] Demo data is labelled synthetic; no private incident data used
- [ ] README numbers match `docs/BENCHMARK.md` and `data/benchmark_results.json`
