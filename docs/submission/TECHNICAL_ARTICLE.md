# Technical Article: Building FixMemory AI

## Overview
FixMemory AI combines FastAPI, React, Hindsight Cloud, Groq and Supabase. It stores verified incident outcomes as memory and uses them in future analyses.

## Architecture
- Frontend: React 18, Vite, Tailwind. Pages for dashboard, new incident, analysis, history, memory, patterns, benchmark.
- Backend: FastAPI with services for analysis, memory, patterns, benchmark.
- Memory: Hindsight Cloud with separate banks for demo, benchmark and test.
- Reasoning: Groq openai/gpt-oss-120b in JSON mode.
- Storage: Supabase Postgres via REST, with SQLite fallback.

## Hindsight integration
- Retain: stores verified feedback with stable document IDs.
- Recall: retrieves ranked evidence with outcome and compatibility.
- Reflect: finds recurring patterns across memories.

## Guardrail
A deterministic check blocks any recommended fix that matches a verified-failed memory with exact compatibility. It removes the fix and promotes an alternative.

## Benchmark
The same model runs twice: with memory and without. Same prompt, schema and guardrail. Metrics: root cause match, fix relevance, quality, forbidden-fix avoidance, grounding, memory hit rate, latency, tokens. Results are saved to JSON.

## Security
Secret redaction before storage and upstream calls. Rate limiting. Body size cap. Safe error messages. No keys in the repository.