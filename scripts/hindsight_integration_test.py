"""Standalone live integration test for Hindsight Cloud.

Run from the repo root with the backend virtualenv:

    backend/.venv/Scripts/python.exe scripts/hindsight_integration_test.py

It makes real API calls with the key in backend/.env and checks:
  - Retain (sync and async), Recall, Reflect
  - persistent memory across sessions (new OS process)
  - memory isolation between two banks
  - successful and failed solution tracking
  - historical evidence retrieval
  - authentication failure (HTTP 401) with a safe error
  - timeout handling with a safe error
  - memory processing delays (operation polling + recall polling)
  - API keys never appear in output

Exit code 0 only when every check passes. Output contains real IDs and timings but no keys.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import hashlib
import json
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.config import Settings  # noqa: E402
from app.errors import HindsightError  # noqa: E402
from app.services.hindsight import HindsightClient  # noqa: E402

LINES: list[str] = []
FAILURES: list[str] = []
SECRETS: list[str] = []


def redact(text: str) -> str:
    cleaned = str(text)
    for secret in SECRETS:
        if secret and secret in cleaned:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    return cleaned


def log(message: str = "") -> None:
    line = redact(message)
    LINES.append(line)
    print(line, flush=True)


def check(name: str, condition: bool, detail: str) -> bool:
    ok = bool(condition)
    log(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    if not ok:
        FAILURES.append(name)
    return ok


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def recall_check_mode(bank: str, feedback_id: str, query: str) -> int:
    """Run in a fresh process: proves memory persists across sessions."""

    async def run() -> int:
        settings = Settings()
        client = HindsightClient(settings)
        try:
            result = await client.recall(bank, query, budget="mid", max_tokens=2000)
        except HindsightError as exc:
            print(json.dumps({"found": False, "error": exc.message}))
            return 1
        except Exception as exc:  # noqa: BLE001 - never echo unknown error text that may hold data
            print(json.dumps({"found": False, "error": f"unexpected error: {type(exc).__name__}"}))
            return 1
        finally:
            await client.aclose()
        matches = [r for r in result["results"] if (r.get("metadata") or {}).get("feedback_id") == feedback_id]
        payload = {
            "found": bool(matches),
            "result_count": len(result["results"]),
            "id": matches[0]["id"] if matches else None,
            "outcome": matches[0]["metadata"].get("outcome") if matches else None,
            "latency_ms": result.get("latency_ms"),
        }
        print(json.dumps(payload))
        return 0 if matches else 1

    return asyncio.run(run())


def make_items(stamp: str) -> dict[str, dict]:
    now = utc_now()
    return {
        "success": {
            "content": (
                "FixMemory AI integration test record. Incident: Redis client raised NOAUTH because the "
                "password was missing after a deploy. Verified successful fix: load the REDIS_PASSWORD "
                "secret from the environment and enable TLS with rediss. Service: session-cache. "
                "Version: 20.11.0. Environment: staging. Outcome: VERIFIED SUCCESS."
            ),
            "context": "verified incident resolution record",
            "timestamp": now,
            "document_id": f"fixmemory-it-success-{stamp}",
            "tags": ["fixmemory", "outcome:verified_success", "env:staging", "it:integration"],
            "observation_scopes": "shared",
            "metadata": {
                "source": "fixmemory-integration-test",
                "feedback_id": f"it-success-{stamp}",
                "service": "session-cache",
                "version": "20.11.0",
                "environment": "staging",
                "outcome": "verified_success",
                "solution_title": "Load REDIS_PASSWORD from env and enable TLS",
                "solution_summary": "Bind the Redis secret in the deploy config and connect with rediss:// and TLS enabled.",
                "failure_notes": "",
            },
        },
        "failed": {
            "content": (
                "FixMemory AI integration test record. Incident: payments-api database connection timeouts "
                "under load after a deploy. Verified FAILED fix: disable connection pooling with NullPool. "
                "The pool exhaustion stayed and latency increased, so this fix must not be repeated for the "
                "same environment and version. Service: payments-api. Version: 18.17.0. Environment: "
                "production. Outcome: VERIFIED FAILED."
            ),
            "context": "verified failed fix record - do not repeat",
            "timestamp": now,
            "document_id": f"fixmemory-it-failed-{stamp}",
            "tags": ["fixmemory", "outcome:verified_failed", "env:production", "it:integration"],
            "observation_scopes": "shared",
            "metadata": {
                "source": "fixmemory-integration-test",
                "feedback_id": f"it-failed-{stamp}",
                "service": "payments-api",
                "version": "18.17.0",
                "environment": "production",
                "outcome": "verified_failed",
                "solution_title": "Disable connection pooling with NullPool",
                "solution_summary": "Set poolclass=NullPool to bypass the connection pool.",
                "failure_notes": "Latency increased and connection timeouts continued.",
            },
        },
        "history": {
            "content": (
                "FixMemory AI integration test record. Historical incident from 2025-03-14: checkout-api "
                "returned 502 errors because the TLS certificate on the ingress had expired. Verified "
                "successful fix: renew the certificate and add an expiry alert at 14 days. Service: "
                "checkout-api. Version: 4.2.1. Environment: production. Outcome: VERIFIED SUCCESS."
            ),
            "context": "verified historical incident resolution record",
            "timestamp": "2025-03-14T09:30:00+00:00",
            "document_id": f"fixmemory-it-history-{stamp}",
            "tags": ["fixmemory", "outcome:verified_success", "env:production", "it:integration"],
            "observation_scopes": "shared",
            "metadata": {
                "source": "fixmemory-integration-test",
                "feedback_id": f"it-history-{stamp}",
                "service": "checkout-api",
                "version": "4.2.1",
                "environment": "production",
                "outcome": "verified_success",
                "solution_title": "Renew ingress TLS certificate and add expiry alert",
                "solution_summary": "Renew the expired ingress certificate and alert 14 days before expiry.",
                "historical": "true",
            },
        },
        "async": {
            "content": (
                "FixMemory AI integration test record (async retain). Incident: orders-worker memory grew "
                "until OOM kills because processed Kafka offsets were stored in an unbounded in-memory map. "
                "Verified successful fix: keep offset state in Redis with a TTL. Service: orders-worker. "
                "Version: 7.4.2. Environment: production. Outcome: VERIFIED SUCCESS."
            ),
            "context": "verified incident resolution record",
            "timestamp": now,
            "document_id": f"fixmemory-it-async-{stamp}",
            "tags": ["fixmemory", "outcome:verified_success", "env:production", "it:integration", "it:async"],
            "observation_scopes": "shared",
            "metadata": {
                "source": "fixmemory-integration-test",
                "feedback_id": f"it-async-{stamp}",
                "service": "orders-worker",
                "version": "7.4.2",
                "environment": "production",
                "outcome": "verified_success",
                "solution_title": "Keep Kafka offset state in Redis with a TTL",
                "solution_summary": "Replace the unbounded in-memory offset map with Redis keys that expire.",
                "failure_notes": "",
            },
        },
        "isolated": {
            "content": (
                "FixMemory AI integration test record (isolation bank). Incident: search-indexer consumer "
                "lag grew after a broker upgrade because fetch.max.bytes was too low. Verified successful "
                "fix: raise fetch.max.bytes to 52428800. Service: search-indexer. Version: 3.9.1. "
                "Environment: staging. Outcome: VERIFIED SUCCESS."
            ),
            "context": "verified incident resolution record",
            "timestamp": now,
            "document_id": f"fixmemory-it-isolated-{stamp}",
            "tags": ["fixmemory", "outcome:verified_success", "env:staging", "it:integration", "it:isolated"],
            "observation_scopes": "shared",
            "metadata": {
                "source": "fixmemory-integration-test",
                "feedback_id": f"it-isolated-{stamp}",
                "service": "search-indexer",
                "version": "3.9.1",
                "environment": "staging",
                "outcome": "verified_success",
                "solution_title": "Raise Kafka fetch.max.bytes to 52428800",
                "solution_summary": "Increase the consumer fetch size so the broker upgrade does not stall fetch requests.",
                "failure_notes": "",
            },
        },
    }


def has_feedback(results: list[dict], feedback_id: str) -> list[dict]:
    return [r for r in results if (r.get("metadata") or {}).get("feedback_id") == feedback_id]


async def run_main() -> int:
    started_at = time.monotonic()
    settings = Settings()
    if not settings.hindsight_configured:
        log("[FAIL] configuration: HINDSIGHT_API_KEY is not set in backend/.env")
        return 2
    SECRETS.append(settings.hindsight_api_key.strip())
    fingerprint = hashlib.sha256(settings.hindsight_api_key.strip().encode()).hexdigest()[:8]
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S") + "-" + uuid.uuid4().hex[:6]
    items = make_items(stamp)
    bank_main = f"{settings.hindsight_test_bank_id}-it-{stamp}"
    bank_iso = f"{bank_main}-iso"

    log("Hindsight Cloud integration test")
    log(f"time_utc: {utc_now()}")
    log(f"base_url: {settings.hindsight_base_url}")
    log(f"run: {stamp}")
    log(f"key_fingerprint_sha256_8: {fingerprint} (key value is never printed)")
    log(f"bank_main: {bank_main}")
    log(f"bank_iso: {bank_iso}")

    client = HindsightClient(settings)
    try:
        # 1. Retain (sync) -------------------------------------------------------------
        ok = await client.retain(bank_main, [items["success"]])
        usage = ok.get("usage") or {}
        check(
            "retain_success",
            ok["success"] is True
            and ok["items_count"] == 1
            and ok["bank_id"] == bank_main
            and ok["async"] is False,
            f"success={ok['success']} items_count={ok['items_count']} async={ok['async']} "
            f"usage_total_tokens={usage.get('total_tokens')} doc={items['success']['document_id']}",
        )
        ok_failed = await client.retain(bank_main, [items["failed"]])
        check(
            "retain_failed_solution",
            ok_failed["success"] is True and ok_failed["items_count"] == 1,
            f"success={ok_failed['success']} doc={items['failed']['document_id']} "
            f"outcome={items['failed']['metadata']['outcome']}",
        )
        ok_history = await client.retain(bank_main, [items["history"]])
        check(
            "retain_historical_evidence",
            ok_history["success"] is True and ok_history["items_count"] == 1,
            f"success={ok_history['success']} doc={items['history']['document_id']} "
            f"incident_date=2025-03-14",
        )

        # 2. Recall with processing-delay handling -------------------------------------
        success_query = (
            "session-cache Redis NOAUTH error after deploy; what verified fix worked in staging version 20.11.0?"
        )
        success_id = items["success"]["metadata"]["feedback_id"]
        recalled = await client.wait_for_recall(
            bank_main,
            success_query,
            match=lambda rs: bool(has_feedback(rs, success_id)),
            timeout=90,
            initial_interval=1.0,
            max_interval=5.0,
        )
        matches = has_feedback(recalled["results"], success_id)
        check(
            "recall_after_processing_delay",
            recalled["ready"] is True and bool(matches),
            f"ready={recalled['ready']} attempts={recalled['attempts']} waited_ms={recalled['waited_ms']} "
            f"recall_latency_ms={recalled['latency_ms']} results={recalled['count']} "
            f"memory_id={matches[0]['id'] if matches else None}",
        )
        success_memory_id = matches[0]["id"] if matches else None
        if matches:
            meta = matches[0]["metadata"]
            check(
                "successful_solution_tracking",
                meta.get("outcome") == "verified_success"
                and meta.get("solution_title") == "Load REDIS_PASSWORD from env and enable TLS"
                and "outcome:verified_success" in matches[0]["tags"]
                and matches[0]["document_id"] == items["success"]["document_id"],
                f"memory_id={matches[0]['id']} outcome={meta.get('outcome')} "
                f"version={meta.get('version')} environment={meta.get('environment')} "
                f"solution_title={meta.get('solution_title')!r} doc={matches[0]['document_id']}",
            )
        else:
            check("successful_solution_tracking", False, "no recalled memory for the successful fix")

        # 3. Failed solution tracking --------------------------------------------------
        failed_query = (
            "payments-api database connection timeouts after deploy; which fix was tried and failed with NullPool?"
        )
        failed_id = items["failed"]["metadata"]["feedback_id"]
        recalled_failed = await client.wait_for_recall(
            bank_main,
            failed_query,
            match=lambda rs: bool(has_feedback(rs, failed_id)),
            timeout=90,
        )
        failed_matches = has_feedback(recalled_failed["results"], failed_id)
        failed_meta = failed_matches[0]["metadata"] if failed_matches else {}
        check(
            "failed_solution_tracking",
            recalled_failed["ready"] is True
            and bool(failed_matches)
            and failed_meta.get("outcome") == "verified_failed"
            and bool(failed_meta.get("failure_notes"))
            and "outcome:verified_failed" in failed_matches[0]["tags"],
            f"ready={recalled_failed['ready']} attempts={recalled_failed['attempts']} "
            f"waited_ms={recalled_failed['waited_ms']} "
            f"memory_id={failed_matches[0]['id'] if failed_matches else None} "
            f"outcome={failed_meta.get('outcome')} version={failed_meta.get('version')} "
            f"environment={failed_meta.get('environment')} failure_notes={failed_meta.get('failure_notes')!r}",
        )

        # 4. Historical evidence retrieval --------------------------------------------
        history_query = "checkout-api 502 errors from an expired ingress TLS certificate; what was the fix?"
        history_id = items["history"]["metadata"]["feedback_id"]
        recalled_history = await client.wait_for_recall(
            bank_main,
            history_query,
            match=lambda rs: bool(has_feedback(rs, history_id)),
            timeout=90,
        )
        history_matches = has_feedback(recalled_history["results"], history_id)
        history_item = history_matches[0] if history_matches else None
        history_meta = history_item["metadata"] if history_item else {}
        check(
            "historical_evidence_retrieval",
            recalled_history["ready"] is True
            and history_item is not None
            and history_meta.get("historical") == "true"
            and history_item.get("document_id") == items["history"]["document_id"]
            and history_item["text"].lower().find("checkout-api") >= 0,
            f"ready={recalled_history['ready']} attempts={recalled_history['attempts']} "
            f"waited_ms={recalled_history['waited_ms']} "
            f"memory_id={history_item['id'] if history_item else None} "
            f"doc={history_item.get('document_id') if history_item else None} "
            f"mentioned_at={history_item.get('mentioned_at') if history_item else None} "
            f"outcome={history_meta.get('outcome')}",
        )

        # 5. Persistent memory across sessions (fresh OS process) ---------------------
        proc = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "--recall-check",
                bank_main,
                success_id,
                success_query,
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
        fresh_session: dict = {}
        try:
            fresh_session = json.loads((proc.stdout or "").strip().splitlines()[-1]) if proc.stdout.strip() else {}
        except (ValueError, IndexError):
            fresh_session = {}
        check(
            "persistent_memory_across_sessions",
            proc.returncode == 0
            and fresh_session.get("found") is True
            and fresh_session.get("outcome") == "verified_success"
            and (success_memory_id is None or fresh_session.get("id") == success_memory_id),
            f"fresh_process_exit={proc.returncode} found={fresh_session.get('found')} "
            f"memory_id={fresh_session.get('id')} caller_memory_id={success_memory_id} "
            f"outcome={fresh_session.get('outcome')} latency_ms={fresh_session.get('latency_ms')} "
            f"results={fresh_session.get('result_count')}",
        )

        # 6. Memory isolation between banks -------------------------------------------
        iso_item = items["isolated"]
        iso_id = iso_item["metadata"]["feedback_id"]
        iso_retain = await client.retain(bank_iso, [iso_item])
        iso_recalled = await client.wait_for_recall(
            bank_iso,
            "search-indexer Kafka consumer lag after broker upgrade; what fixed it in staging?",
            match=lambda rs: bool(has_feedback(rs, iso_id)),
            timeout=90,
        )
        iso_matches = has_feedback(iso_recalled["results"], iso_id)
        check(
            "isolation_own_bank_recall",
            iso_retain["success"] is True and iso_recalled["ready"] is True and bool(iso_matches),
            f"iso_retain_success={iso_retain['success']} ready={iso_recalled['ready']} "
            f"attempts={iso_recalled['attempts']} waited_ms={iso_recalled['waited_ms']} "
            f"memory_id={iso_matches[0]['id'] if iso_matches else None}",
        )
        leak_in_iso = []
        for fid in (success_id, failed_id, history_id):
            iso_result = await client.recall(
                bank_iso, success_query if fid == success_id else (
                    failed_query if fid == failed_id else history_query
                ), budget="low", max_tokens=1500
            )
            leak_in_iso.extend(r["id"] for r in has_feedback(iso_result["results"], fid))
        main_iso_recall = await client.recall(
            bank_main, "search-indexer Kafka fetch.max.bytes consumer lag", budget="low", max_tokens=1500
        )
        leak_in_main = [r["id"] for r in has_feedback(main_iso_recall["results"], iso_id)]
        check(
            "memory_isolation_between_banks",
            not leak_in_iso and not leak_in_main,
            f"main_bank_leaked_into_iso={leak_in_iso} iso_bank_leaked_into_main={leak_in_main} "
            f"iso_recall_count={main_iso_recall['count']}",
        )

        # 7. Reflect -------------------------------------------------------------------
        schema = {
            "type": "object",
            "properties": {
                "summary": {"type": "string"},
                "lessons": {"type": "array", "items": {"type": "string"}},
                "failed_fixes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["summary", "lessons", "failed_fixes"],
        }
        reflected = await client.reflect(
            bank_main,
            "What lessons and failed fixes exist for Redis authentication, database connection timeouts and TLS certificates?",
            response_schema=schema,
            budget="low",
            include_facts=True,
        )
        source_ids = [m["id"] for m in reflected["based_on"]["memories"]]
        check(
            "reflect",
            bool(reflected["text"].strip())
            and isinstance(reflected["based_on"]["memories"], list)
            and len(source_ids) > 0,
            f"latency_ms={reflected['latency_ms']} text_chars={len(reflected['text'])} "
            f"sources={len(source_ids)} usage_total_tokens={(reflected.get('usage') or {}).get('total_tokens')} "
            f"structured_output={'yes' if reflected['structured_output'] else 'no'} "
            f"structured_output_error={reflected['structured_output_error']!r} "
            f"source_ids_sample={source_ids[:3]}",
        )

        # 8. Authentication failure -----------------------------------------------------
        bad_key = "hsk_" + "x" * 32
        SECRETS.append(bad_key)
        bad_client = HindsightClient(settings.model_copy(update={"hindsight_api_key": bad_key}))
        auth_ok = False
        auth_detail = ""
        try:
            await bad_client.recall(bank_main, "ping")
            auth_detail = "no error raised for an invalid key"
        except HindsightError as exc:
            auth_ok = (
                exc.upstream_status == 401
                and "401" in exc.message
                and settings.hindsight_api_key not in exc.message
                and bad_key not in exc.message
            )
            auth_detail = (
                f"upstream_status={exc.upstream_status} status_code={exc.status_code} "
                f"message={exc.message!r}"
            )
        finally:
            await bad_client.aclose()
        check("auth_failure_handled", auth_ok, auth_detail)

        # 9. Timeout -------------------------------------------------------------------
        slow_client = HindsightClient(settings.model_copy(update={"hindsight_timeout_seconds": 0.05}))
        timeout_ok = False
        timeout_detail = ""
        t0 = time.monotonic()
        try:
            await slow_client.recall(bank_main, "ping timeout check")
            timeout_detail = "no error raised when timeout was 0.05s"
        except HindsightError as exc:
            timeout_ok = (
                "did not respond in time" in exc.message
                and exc.status_code == 502
                and settings.hindsight_api_key not in exc.message
            )
            timeout_detail = (
                f"elapsed_ms={int((time.monotonic() - t0) * 1000)} status_code={exc.status_code} "
                f"upstream_status={exc.upstream_status} message={exc.message!r}"
            )
        finally:
            await slow_client.aclose()
        check("timeout_handled", timeout_ok, timeout_detail)

        # 10. Async Retain operation polling + recall polling ---------------------------
        async_item = items["async"]
        async_id = async_item["metadata"]["feedback_id"]
        queued = await client.retain(bank_main, [async_item], async_=True)
        operation_id = queued.get("operation_id")
        check(
            "async_retain_queued",
            queued["success"] is True and queued["async"] is True and bool(operation_id),
            f"success={queued['success']} async={queued['async']} operation_id={operation_id} "
            f"doc={async_item['document_id']}",
        )
        if operation_id:
            operation = await client.wait_for_operation(
                bank_main,
                str(operation_id),
                timeout=180,
                initial_interval=1.0,
                max_interval=5.0,
            )
            check(
                "async_operation_completed",
                operation["status"] == "completed",
                f"operation_id={operation['operation_id']} status={operation['status']} "
                f"polls={operation['polls']} waited_ms={operation['waited_ms']} "
                f"completed_at={operation.get('completed_at')}",
            )
            async_query = (
                "orders-worker OOM kills from an unbounded in-memory Kafka offset map; what fix worked in production?"
            )
            async_recalled = await client.wait_for_recall(
                bank_main,
                async_query,
                match=lambda rs: bool(has_feedback(rs, async_id)),
                timeout=90,
            )
            async_matches = has_feedback(async_recalled["results"], async_id)
            check(
                "async_retain_recalled_after_delay",
                async_recalled["ready"] is True and bool(async_matches),
                f"ready={async_recalled['ready']} attempts={async_recalled['attempts']} "
                f"waited_ms={async_recalled['waited_ms']} "
                f"memory_id={async_matches[0]['id'] if async_matches else None}",
            )

    except HindsightError as exc:
        check(
            "unexpected_hindsight_error",
            False,
            f"status_code={exc.status_code} upstream_status={exc.upstream_status} message={exc.message!r}",
        )
    except Exception as exc:  # noqa: BLE001
        import traceback

        tb = traceback.format_exc()
        log(redact(tb))
        check("unexpected_error", False, f"{type(exc).__name__}: {exc}")
    finally:
        await client.aclose()

    # Cleanup temporary banks (best effort; a cleanup warning is not a test failure).
    cleanup = HindsightClient(settings)
    for bank in (bank_main, bank_iso):
        try:
            await cleanup.delete_bank(bank)
            log(f"cleanup: deleted temporary bank {bank}")
        except Exception as exc:  # noqa: BLE001
            log(f"cleanup: WARN could not delete {bank}: {type(exc).__name__} {redact(str(exc))[:160]}")
    await cleanup.aclose()

    # Secret check: the real key must not appear anywhere in the captured output.
    output_text = "\n".join(LINES)
    leaked = any(secret and secret in output_text for secret in SECRETS)
    check("no_api_key_in_output", not leaked, f"key_fingerprint_sha256_8={fingerprint} leaked={leaked}")

    elapsed_ms = int((time.monotonic() - started_at) * 1000)
    passed = len([line for line in LINES if line.startswith("[PASS]")])
    log("")
    log(f"summary: passed={passed} failed={len(FAILURES)} elapsed_ms={elapsed_ms}")
    if FAILURES:
        log(f"failed_checks: {', '.join(FAILURES)}")
        log("RESULT: FAIL - do not proceed")
        return 1
    log("RESULT: PASS - real Hindsight Cloud integration verified")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Standalone Hindsight Cloud integration test")
    parser.add_argument("--recall-check", nargs=3, metavar=("BANK", "FEEDBACK_ID", "QUERY"))
    args = parser.parse_args()
    if args.recall_check:
        bank, feedback_id, query = args.recall_check
        return recall_check_mode(bank, feedback_id, query)
    return asyncio.run(run_main())


if __name__ == "__main__":
    raise SystemExit(main())
