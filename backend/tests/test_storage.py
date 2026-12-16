import json

import httpx

from app.storage import SQLiteStorage, SupabaseStorage, now_iso


async def test_sqlite_storage_crud_and_stats(tmp_path):
    storage = SQLiteStorage(tmp_path / "store.db")
    await storage.init()
    incident = await storage.create_incident(
        {"id": "inc-1", "created_at": now_iso(), "title": "t", "description": "", "error_logs": "", "service": "s", "language": "", "framework": "", "dependency": "", "version": "1.0.0", "environment": "production", "severity": "high", "reporter": "", "redacted_count": 0, "status": "open", "raw": {}}
    )
    assert incident["id"] == "inc-1"
    assert incident["raw"] == {}
    assert (await storage.get_incident("inc-1"))["title"] == "t"
    assert (await storage.get_incident("missing")) is None

    analysis = await storage.create_analysis(
        {"id": "an-1", "incident_id": "inc-1", "created_at": now_iso(), "mode": "with_hindsight", "use_memory": True, "root_cause_category": "cat", "confidence": 0.5, "evidence_count": 1, "guardrail_triggered": False, "model": "m", "latency_ms": 10, "result": {"a": 1}}
    )
    assert analysis["use_memory"] is True
    assert analysis["guardrail_triggered"] is False
    assert (await storage.list_analyses("inc-1"))[0]["result"] == {"a": 1}

    feedback = await storage.create_feedback(
        {"id": "fb-1", "incident_id": "inc-1", "analysis_id": "an-1", "created_at": now_iso(), "outcome": "success", "verified": True, "applied_fix": "", "notes": "ok", "developer": "d", "hindsight_synced": False, "hindsight_document_id": "fixmemory-feedback-fb-1", "sync_error": "pending", "retain_usage": None}
    )
    assert feedback["verified"] is True
    assert feedback["hindsight_synced"] is False
    updated = await storage.update_feedback("fb-1", {"hindsight_synced": True, "sync_error": None, "retain_usage": {"total_tokens": 5}})
    assert updated["hindsight_synced"] is True
    assert updated["sync_error"] is None
    assert updated["retain_usage"] == {"total_tokens": 5}

    await storage.create_memory_event({"id": "ev-1", "feedback_id": "fb-1", "incident_id": "inc-1", "created_at": now_iso(), "event_type": "retain_success", "document_id": "doc", "content": "c", "metadata": {"k": "v"}, "status": "synced", "error": None})
    stats = await storage.memory_stats()
    assert stats["feedback_total"] == 1
    assert stats["verified_success"] == 1
    assert stats["pending_sync"] == 0
    assert stats["retain_success"] == 1
    assert (await storage.list_memory_events())[0]["metadata"] == {"k": "v"}

    report = {"id": "rp-1", "created_at": now_iso(), "summary": "s", "recurring_patterns": []}
    await storage.save_pattern_report(report)
    latest = await storage.get_latest_pattern_report()
    assert latest["id"] == "rp-1"
    assert latest["summary"] == "s"

    run = {"id": "run-1", "created_at": now_iso(), "status": "completed", "config": {"model": "m"}, "summary": {"sample_size": 1}, "per_incident": [{"id": "eval-1"}]}
    await storage.save_benchmark_run(run)
    latest_run = await storage.get_latest_benchmark_run()
    assert latest_run["id"] == "run-1"
    assert latest_run["per_incident"] == [{"id": "eval-1"}]
    await storage.close()


async def test_supabase_storage_request_shape():
    recorded: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        recorded.append(request)
        if request.method == "POST":
            body = json.loads(request.content)
            return httpx.Response(201, json=[body])
        if request.method == "PATCH":
            body = json.loads(request.content)
            return httpx.Response(200, json=[{"id": "fb-1", **body}])
        return httpx.Response(200, json=[])

    storage = SupabaseStorage("https://demo.supabase.co", "service-key-test", "FixMemoryAI/1.0")
    await storage.close()
    storage._http = httpx.AsyncClient(
        base_url="https://demo.supabase.co",
        headers={
            "apikey": "service-key-test",
            "Authorization": "Bearer service-key-test",
            "Content-Type": "application/json",
            "User-Agent": "FixMemoryAI/1.0",
        },
        transport=httpx.MockTransport(handler),
    )

    row = await storage.create_incident({"id": "inc-1", "created_at": now_iso(), "title": "t", "description": "", "error_logs": "", "service": "s", "language": "", "framework": "", "dependency": "", "version": "", "environment": "production", "severity": "high", "reporter": "", "redacted_count": 0, "status": "open", "raw": {}})
    assert row["id"] == "inc-1"
    request = recorded[0]
    assert request.url.path == "/rest/v1/fixmemory_incidents"
    assert request.headers["apikey"] == "service-key-test"
    assert request.headers["authorization"] == "Bearer service-key-test"
    assert request.headers["prefer"] == "return=representation"
    assert request.headers["user-agent"] == "FixMemoryAI/1.0"

    updated = await storage.update_feedback("fb-1", {"hindsight_synced": True, "sync_error": None})
    assert updated["hindsight_synced"] is True
    patch_request = recorded[1]
    assert patch_request.method == "PATCH"
    assert patch_request.url.params["id"] == "eq.fb-1"
    patch_body = json.loads(patch_request.content)
    assert patch_body == {"hindsight_synced": True, "sync_error": None}

    await storage.close()


async def test_supabase_storage_maps_errors_to_safe_storage_error():
    from app.errors import StorageError

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"message": "internal db secret detail"})

    storage = SupabaseStorage("https://demo.supabase.co", "service-key-test")
    await storage.close()
    storage._http = httpx.AsyncClient(base_url="https://demo.supabase.co", transport=httpx.MockTransport(handler))
    try:
        try:
            await storage.list_incidents()
            raise AssertionError("expected StorageError")
        except StorageError as exc:
            assert "HTTP 500" in exc.message
            assert "secret detail" not in exc.message
            assert exc.status_code == 503
    finally:
        await storage.close()
