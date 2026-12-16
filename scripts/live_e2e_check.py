"""Live end-to-end check against a running FixMemory AI API.

Proves, with real services:
  1. Seed synthetic history into the demo bank.
  2. Analyze an incident with Hindsight memory and show evidence.
  3. Submit human-verified feedback and store it with Hindsight Retain.
  4. Analyze a similar incident in a new request and recall the new memory.
  5. Analyze a second incident where a verified-failed fix exists.
  6. Run Hindsight Reflect for recurring patterns.

Usage: python scripts/live_e2e_check.py [base_url]
Writes real output to docs/evidence/live-e2e-<date>.txt. Never prints secrets.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARGS = [arg for arg in sys.argv[1:] if not arg.startswith("--")]
SKIP_SEED = "--skip-seed" in sys.argv
BASE = (ARGS[0] if ARGS else "http://127.0.0.1:8000").rstrip("/")
EVIDENCE = ROOT / "docs" / "evidence"
LINES: list[str] = []


def log(message: str) -> None:
    print(message)
    LINES.append(message)


def call(method: str, path: str, payload: dict | None = None, timeout: int = 300) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        f"{BASE}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "FixMemoryAI-e2e/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            return response.status, (json.loads(body) if body else {})
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(body)
        except json.JSONDecodeError:
            return exc.code, {"raw": body[:500]}


def incident_from(entry: dict) -> dict:
    return {
        "title": entry["title"],
        "description": entry["description"],
        "error_logs": entry["error_logs"],
        "service": entry["service"],
        "language": entry["language"],
        "framework": entry["framework"],
        "dependency": entry["dependency"],
        "version": entry["version"],
        "environment": entry["environment"],
        "severity": entry["severity"],
        "reporter": "live-e2e",
    }


def main() -> int:
    ok = True
    log(f"# FixMemory AI live end-to-end check — {dt.datetime.now(dt.timezone.utc).isoformat()}")
    log(f"API: {BASE}")

    status, health = call("GET", "/api/health")
    log(f"\n## Health: HTTP {status} {json.dumps(health)}")
    if status != 200 or not health.get("hindsight", {}).get("configured") or not health.get("groq", {}).get("configured"):
        log("FAIL: services not configured")
        return 1
    status, config = call("GET", "/api/config")
    log(f"config: storage={config.get('storage_backend')} bank={config.get('hindsight_bank_id')} model={config.get('groq_model')}")

    evaluation = json.loads((ROOT / "data" / "evaluation_incidents.json").read_text(encoding="utf-8"))
    eval_by_id = {item["id"]: item for item in evaluation}

    # 1. Seed demo memory
    log("\n## 1. Seed synthetic history into the demo bank")
    if SKIP_SEED:
        log("skipped (--skip-seed): demo bank was already seeded in this session")
    else:
        status, seed = call("POST", "/api/memory/seed", {"limit": 24})
        log(f"POST /api/memory/seed -> HTTP {status}")
        if status != 200:
            log(f"FAIL seed: {json.dumps(seed)[:400]}")
            return 1
        log(f"seeded={seed.get('seeded')} chunks={seed.get('chunks')} bank={seed.get('bank_id')} usage={json.dumps(seed.get('usage'))}")

    # 2. Analyze eval-01 with memory
    log("\n## 2. Analyze eval-01 (checkout-api pg pool timeouts) with Hindsight")
    status, result = call("POST", "/api/incidents/analyze", {"incident": incident_from(eval_by_id["eval-01"]), "use_memory": True})
    log(f"POST /api/incidents/analyze -> HTTP {status}")
    if status != 200:
        log(f"FAIL analyze: {json.dumps(result)[:500]}")
        return 1
    log(f"mode={result.get('mode')} memory_used={result.get('memory_used')} evidence={len(result.get('evidence', []))} cited={result.get('cited_memory_ids')}")
    log(f"root_cause: {result['root_cause']['summary'][:300]}")
    log(f"confidence={result['root_cause']['confidence']} category={result['root_cause']['category']}")
    log(f"recommended_fix: {result['recommended_fix']['title'] if result.get('recommended_fix') else None}")
    log(f"guardrail: {json.dumps(result.get('guardrail'))[:400]}")
    for item in result.get("evidence", []):
        log(f"  evidence id={item['id']} outcome={item['outcome']} compat={item['compatibility']} score={item['score']} service={item['service']} version={item['memory_version']} env={item['memory_environment']} text={item['text'][:140]}")
    if result.get("mode") != "with_hindsight" or not result.get("evidence"):
        log("FAIL: expected memory evidence")
        ok = False
    incident_id = result["incident_id"]

    # 3. Verified feedback -> Retain
    log("\n## 3. Submit human-verified success feedback")
    recommended = result.get("recommended_fix") or {}
    applied = f"{recommended.get('title', '')}: {recommended.get('summary', '')}".strip(": ")
    status, feedback_response = call(
        "POST",
        f"/api/incidents/{incident_id}/feedback",
        {
            "outcome": "success",
            "verified": True,
            "applied_fix": applied[:3900],
            "notes": "Live e2e check: fix applied and verified by the operator.",
            "developer": "FixMemory live check",
        },
    )
    log(f"POST /api/incidents/{incident_id}/feedback -> HTTP {status}")
    if status != 201:
        log(f"FAIL feedback: {json.dumps(feedback_response)[:500]}")
        return 1
    feedback = feedback_response["feedback"]
    log(f"feedback_id={feedback['id']} hindsight_synced={feedback['hindsight_synced']} sync_error={feedback.get('sync_error')}")
    log(f"memory_event: {feedback_response.get('memory_event', {}).get('event_type')} status={feedback_response.get('memory_event', {}).get('status')}")
    if not feedback.get("hindsight_synced"):
        log("FAIL: feedback was not stored in Hindsight")
        ok = False

    # 4. New session: similar incident should recall the new memory
    log("\n## 4. New request: similar incident should recall the new feedback memory")
    similar = incident_from(eval_by_id["eval-01"])
    similar["title"] = "Checkout API pg pool timeouts after promo-code retry deploy"
    similar["description"] = "After the promo-code retry handler was deployed, checkout requests time out connecting to Postgres. Restarting pods helps for a short time."
    status, second = call("POST", "/api/incidents/analyze", {"incident": similar, "use_memory": True})
    log(f"POST /api/incidents/analyze -> HTTP {status}")
    if status != 200:
        log(f"FAIL second analyze: {json.dumps(second)[:500]}")
        return 1
    log(f"mode={second.get('mode')} evidence={len(second.get('evidence', []))} cited={second.get('cited_memory_ids')}")
    new_memory = [item for item in second.get("evidence", []) if item.get("metadata", {}).get("feedback_id") == feedback["id"]]
    for item in second.get("evidence", []):
        log(f"  evidence id={item['id']} outcome={item['outcome']} compat={item['compatibility']} feedback_id={item.get('metadata', {}).get('feedback_id')} text={item['text'][:140]}")
    if new_memory:
        log(f"PASS: new memory recalled in a separate request: id={new_memory[0]['id']} outcome={new_memory[0]['outcome']} compat={new_memory[0]['compatibility']}")
    else:
        log("FAIL: the newly retained feedback memory was not recalled")
        ok = False

    # 5. Failed-fix guardrail scenario (eval-02: SQLAlchemy pool, failed NullPool memory exists)
    log("\n## 5. Analyze eval-02 (catalog-api SQLAlchemy pool) where a verified-failed fix exists")
    status, third = call("POST", "/api/incidents/analyze", {"incident": incident_from(eval_by_id["eval-02"]), "use_memory": True})
    log(f"POST /api/incidents/analyze -> HTTP {status}")
    if status != 200:
        log(f"FAIL third analyze: {json.dumps(third)[:500]}")
        return 1
    log(f"mode={third.get('mode')} evidence={len(third.get('evidence', []))} cited={third.get('cited_memory_ids')}")
    log(f"recommended_fix: {third['recommended_fix']['title'] if third.get('recommended_fix') else None}")
    log(f"guardrail: {json.dumps(third.get('guardrail'))[:500]}")
    log(f"avoided_solutions: {json.dumps(third.get('avoided_solutions'))[:400]}")
    failed_evidence = [item for item in third.get("evidence", []) if item["outcome"] == "verified_failed"]
    for item in third.get("evidence", []):
        log(f"  evidence id={item['id']} outcome={item['outcome']} compat={item['compatibility']} text={item['text'][:140]}")
    if not failed_evidence:
        log("WARN: no verified_failed memory was recalled for eval-02")
    else:
        log(f"verified_failed memory recalled: {failed_evidence[0]['id']} compat={failed_evidence[0]['compatibility']}")

    # 6. Reflect
    log("\n## 6. Hindsight Reflect for recurring patterns")
    status, report = call("POST", "/api/patterns/reflect", {"focus": "database connection pool incidents"})
    log(f"POST /api/patterns/reflect -> HTTP {status}")
    if status != 200:
        log(f"FAIL reflect: {json.dumps(report)[:500]}")
        ok = False
    else:
        log(f"summary: {str(report.get('summary'))[:300]}")
        log(f"patterns={len(report.get('recurring_patterns', []))} lessons={len(report.get('lessons', []))} sources={len(report.get('sources', []))} structured={report.get('structured_output_available')}")
        for pattern in report.get("recurring_patterns", [])[:4]:
            log(f"  pattern: {pattern['title']} — {pattern['description'][:160]}")
        for lesson in report.get("lessons", [])[:4]:
            log(f"  lesson: {lesson[:200]}")
        if not report.get("sources"):
            log("WARN: reflect returned no source memories")

    # 7. Historical memory retrieval endpoint
    log("\n## 7. Historical memory retrieval via POST /api/memory/recall")
    status, recalled = call(
        "POST",
        "/api/memory/recall",
        {
            "query": "payments-api database pool timeouts after deploy; client not released",
            "service": "payments-api",
            "version": "18.17.0",
            "environment": "production",
            "limit": 5,
        },
    )
    log(f"POST /api/memory/recall -> HTTP {status}")
    if status != 200:
        log(f"FAIL memory recall: {json.dumps(recalled)[:500]}")
        ok = False
    else:
        log(f"count={recalled.get('count')} raw_count={recalled.get('raw_count')} latency_ms={recalled.get('latency_ms')} warnings={recalled.get('warnings')}")
        for item in recalled.get("items", [])[:5]:
            log(f"  recall item id={item['id']} outcome={item['outcome']} compat={item['compatibility']} score={item['score']} service={item['service']} title={item['solution_title'][:80]}")
        if recalled.get("count", 0) > 0:
            log("PASS: historical evidence retrieved without calling Groq")
        else:
            log("FAIL: memory recall returned no items")
            ok = False

    # 8. Stats
    status, stats = call("GET", "/api/memory/stats")
    log(f"\n## Memory stats: HTTP {status} {json.dumps(stats)}")
    status, incidents = call("GET", "/api/incidents?limit=5")
    log(f"recent incidents: {incidents.get('count')}")

    log(f"\nOVERALL: {'PASS' if ok else 'FAIL'}")
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    out = EVIDENCE / f"live-e2e-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d')}.txt"
    out.write_text("\n".join(LINES) + "\n", encoding="utf-8")
    print(f"Saved evidence to {out.relative_to(ROOT)}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
