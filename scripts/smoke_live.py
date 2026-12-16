"""Phase 0 live smoke check for Hindsight Cloud and Groq.

Uses only the Python standard library so it runs before any pip install.
Reads keys from backend/.env. Never prints key values.
Writes real output to docs/evidence/live-smoke-<date>.txt.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / "backend" / ".env"
EVIDENCE_DIR = ROOT / "docs" / "evidence"


def load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def request_json(
    method: str,
    url: str,
    headers: dict[str, str],
    payload: dict | None = None,
    timeout: int = 90,
) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, (json.loads(body) if body else {})
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(body)
        except Exception:
            parsed = {"raw": body[:500]}
        return exc.code, parsed


def safe_error(payload: dict) -> str:
    text = json.dumps(payload)
    text = re.sub(r"(hsk_|gsk_|sk_)[A-Za-z0-9_\-]+", r"\1***", text)
    return text[:400]


def main() -> int:
    env = load_env(ENV_PATH)
    hs_key = env.get("HINDSIGHT_API_KEY", "")
    hs_base = env.get("HINDSIGHT_BASE_URL", "https://api.hindsight.vectorize.io").rstrip("/")
    test_bank = env.get("HINDSIGHT_TEST_BANK_ID", "fixmemory-ai-test")
    groq_key = env.get("GROQ_API_KEY", "")
    groq_base = env.get("GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
    groq_model = env.get("GROQ_MODEL", "openai/gpt-oss-120b")

    lines: list[str] = []
    ok = True

    def log(msg: str) -> None:
        print(msg)
        lines.append(msg)

    log(f"# FixMemory AI live smoke check — {dt.datetime.now(dt.timezone.utc).isoformat()}")

    # ---------- Hindsight ----------
    log("\n## Hindsight")
    if not hs_key:
        log("BLOCKED: HINDSIGHT_API_KEY is empty")
        ok = False
    else:
        hs_headers = {
            "Authorization": f"Bearer {hs_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "FixMemoryAI/1.0",
        }
        base = f"{hs_base}/v1/default/banks/{test_bank}"

        status, body = request_json(
            "PUT",
            base,
            hs_headers,
            {
                "name": test_bank,
                "mission": "FixMemory AI test bank for live contract checks. Safe to reuse.",
            },
        )
        log(f"PUT bank -> HTTP {status}")
        if status >= 300:
            log(f"bank error: {safe_error(body)}")
            ok = False
        else:
            log(f"bank keys: {sorted(body.keys())[:10]}")

        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S")
        doc_id = f"fixmemory-smoke-{stamp}"
        item = {
            "content": (
                "FixMemory AI live smoke record. Incident: Node.js payment API returned "
                "'timeout exceeded when trying to connect' from the pg pool. Root cause: "
                "a database client was not released on an error path, so the connection pool "
                "was exhausted. Verified successful fix: release the client in a finally block "
                "and set idleTimeoutMillis to 10000. Service: payments-api. Version: 18.17.0. "
                "Environment: production. Outcome: VERIFIED_SUCCESS."
            ),
            "context": "verified incident resolution record",
            "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
            "document_id": doc_id,
            "tags": ["fixmemory", "outcome:verified_success", "env:production", "service:payments-api"],
            "observation_scopes": "shared",
            "metadata": {
                "source": "fixmemory-ai",
                "schema_version": "1",
                "feedback_id": f"smoke-{stamp}",
                "service": "payments-api",
                "version": "18.17.0",
                "environment": "production",
                "outcome": "verified_success",
                "solution_title": "Release pg client in finally and tune idle timeout",
                "solution_summary": "Release the database client on every error path and set idleTimeoutMillis to 10000.",
            },
        }
        t0 = time.perf_counter()
        status, body = request_json(
            "POST", f"{base}/memories", hs_headers, {"items": [item], "async": False}, timeout=180
        )
        log(f"POST retain -> HTTP {status} in {int((time.perf_counter() - t0) * 1000)} ms")
        log(f"retain response: {json.dumps({k: body.get(k) for k in ('success', 'bank_id', 'items_count', 'async', 'usage') if k in body})}")
        if status >= 300 or not body.get("success"):
            log(f"retain error: {safe_error(body)}")
            ok = False

        time.sleep(2)
        query = (
            "payments-api Node.js pg pool timeout exceeded when trying to connect; "
            "how was the database connection leak fixed in production version 18?"
        )
        status, body = request_json(
            "POST",
            f"{base}/memories/recall",
            hs_headers,
            {"query": query, "budget": "mid", "max_tokens": 2000},
            timeout=180,
        )
        results = body.get("results", []) if isinstance(body, dict) else []
        log(f"POST recall -> HTTP {status}, results={len(results)}")
        if status >= 300:
            log(f"recall error: {safe_error(body)}")
            ok = False
        else:
            hit = next((r for r in results if (r.get("metadata") or {}).get("feedback_id") == f"smoke-{stamp}"), None)
            if hit:
                log(f"recall MATCH id={hit.get('id')} type={hit.get('type')} scores={json.dumps(hit.get('scores'))}")
                log(f"matched fact: {str(hit.get('text'))[:240]}")
            else:
                log("recall: smoke record not in top results. Top facts:")
                for r in results[:3]:
                    log(f"  - id={r.get('id')} type={r.get('type')} meta_feedback={(r.get('metadata') or {}).get('feedback_id')} text={str(r.get('text'))[:160]}")
                log("RESULT: recall did not return the retained record")
                ok = False

        status, body = request_json(
            "POST",
            f"{base}/reflect",
            hs_headers,
            {
                "query": "What database connection leak lesson was learned for the payments-api service?",
                "budget": "low",
                "include": {"facts": {}},
                "response_schema": {
                    "type": "object",
                    "properties": {
                        "summary": {"type": "string"},
                        "lessons": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["summary", "lessons"],
                },
            },
            timeout=180,
        )
        log(f"POST reflect -> HTTP {status}")
        if status >= 300:
            log(f"reflect error: {safe_error(body)}")
            ok = False
        else:
            structured = body.get("structured_output")
            based_on = (body.get("based_on") or {}).get("memories") or []
            log(f"reflect structured_output present={structured is not None}, based_on_memories={len(based_on)}, usage={json.dumps(body.get('usage'))}")
            log(f"reflect text: {str(body.get('text', ''))[:300]}")
            if body.get("structured_output_error"):
                log(f"structured_output_error: {body.get('structured_output_error')}")
            if not body.get("text"):
                ok = False

    # ---------- Groq ----------
    log("\n## Groq")
    if not groq_key:
        log("BLOCKED: GROQ_API_KEY is empty")
        ok = False
    else:
        groq_headers = {
            "Authorization": f"Bearer {groq_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            # Groq's edge blocks the default Python-urllib user agent.
            "User-Agent": "FixMemoryAI/1.0",
        }
        status, body = request_json("GET", f"{groq_base}/models", groq_headers)
        model_ids = [m.get("id") for m in body.get("data", [])] if isinstance(body, dict) else []
        log(f"GET models -> HTTP {status}, count={len(model_ids)}")
        if status >= 300:
            log(f"groq models error: {safe_error(body)}")
            ok = False
        else:
            log(f"configured model '{groq_model}' present={groq_model in model_ids}")
            if groq_model not in model_ids:
                preferred = [m for m in model_ids if any(k in m for k in ("gpt-oss", "qwen3", "llama-3.3"))]
                log(f"candidate models: {preferred[:10]}")
                ok = False

            t0 = time.perf_counter()
            status, body = request_json(
                "POST",
                f"{groq_base}/chat/completions",
                groq_headers,
                {
                    "model": groq_model,
                    "temperature": 0.1,
                    "max_tokens": 300,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": "Return only a JSON object with keys ok (boolean), service (string), reason (string)."},
                        {"role": "user", "content": "Reply with ok=true, service='fixmemory-ai', reason='smoke check'."},
                    ],
                },
                timeout=90,
            )
            elapsed = int((time.perf_counter() - t0) * 1000)
            log(f"POST chat/completions -> HTTP {status} in {elapsed} ms")
            if status >= 300:
                log(f"groq chat error: {safe_error(body)}")
                ok = False
            else:
                content = body.get("choices", [{}])[0].get("message", {}).get("content", "")
                usage = body.get("usage")
                try:
                    parsed = json.loads(content)
                    log(f"json parsed: {json.dumps(parsed)[:200]}")
                except Exception:
                    log(f"JSON parse failed. content={str(content)[:200]}")
                    ok = False
                log(f"usage: {json.dumps(usage)}")
                if not usage or not usage.get("total_tokens"):
                    ok = False

    log(f"\nOVERALL: {'PASS' if ok else 'FAIL'}")
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    out = EVIDENCE_DIR / f"live-smoke-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d')}.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nSaved evidence to {out.relative_to(ROOT)}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
