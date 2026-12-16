"""Live Supabase contract test. Run only with: pytest -m live

Writes one incident, analysis, feedback and memory event with unique UUIDs,
reads them back through SupabaseStorage, then deletes the test rows.
Never prints keys.
"""

from __future__ import annotations

import httpx
import pytest

from app.config import Settings
from app.storage import SupabaseStorage, now_iso

pytestmark = pytest.mark.live


async def test_live_supabase_roundtrip_and_cleanup():
    settings = Settings()
    if settings.storage_kind != "supabase" or not settings.supabase_url or not settings.supabase_service_key:
        pytest.skip("Supabase is not configured (needs SUPABASE_URL and SUPABASE_SERVICE_KEY)")

    import uuid

    stamp = uuid.uuid4().hex
    incident_id = str(uuid.uuid4())
    analysis_id = str(uuid.uuid4())
    feedback_id = str(uuid.uuid4())
    event_id = str(uuid.uuid4())
    created_at = now_iso()

    storage = SupabaseStorage(settings.supabase_url, settings.supabase_service_key, settings.user_agent)
    cleanup_ids: list[tuple[str, str]] = []
    try:
        incident = await storage.create_incident(
            {
                "id": incident_id,
                "created_at": created_at,
                "title": f"Live Supabase contract test {stamp[:8]}",
                "description": "Contract test row. Safe to delete.",
                "error_logs": "Error: contract test log line",
                "service": "live-test-service",
                "language": "Python",
                "framework": "FastAPI",
                "dependency": "",
                "version": "1.0.0",
                "environment": "testing",
                "severity": "low",
                "reporter": "live-test",
                "redacted_count": 0,
                "status": "open",
                "raw": {},
            }
        )
        cleanup_ids.append(("fixmemory_incidents", incident_id))
        assert incident["id"] == incident_id

        analysis = await storage.create_analysis(
            {
                "id": analysis_id,
                "incident_id": incident_id,
                "created_at": created_at,
                "mode": "with_hindsight",
                "use_memory": True,
                "root_cause_category": "contract_test",
                "confidence": 0.5,
                "evidence_count": 0,
                "guardrail_triggered": False,
                "model": settings.groq_model,
                "latency_ms": 1,
                "result": {"note": "live contract test", "analysis_id": analysis_id},
            }
        )
        cleanup_ids.append(("fixmemory_analyses", analysis_id))
        assert analysis["use_memory"] is True
        assert analysis["result"]["analysis_id"] == analysis_id

        feedback = await storage.create_feedback(
            {
                "id": feedback_id,
                "incident_id": incident_id,
                "analysis_id": analysis_id,
                "created_at": created_at,
                "outcome": "success",
                "verified": True,
                "applied_fix": "Contract test fix",
                "notes": "Contract test note",
                "developer": "live-test",
                "hindsight_synced": False,
                "hindsight_document_id": f"fixmemory-feedback-{feedback_id}",
                "sync_error": "pending",
                "retain_usage": None,
            }
        )
        cleanup_ids.append(("fixmemory_feedback", feedback_id))
        assert feedback["verified"] is True
        assert feedback["hindsight_synced"] is False

        updated = await storage.update_feedback(
            feedback_id,
            {"hindsight_synced": True, "sync_error": None, "retain_usage": {"total_tokens": 12}},
        )
        assert updated is not None
        assert updated["hindsight_synced"] is True
        assert updated["sync_error"] is None
        assert updated["retain_usage"]["total_tokens"] == 12

        event = await storage.create_memory_event(
            {
                "id": event_id,
                "feedback_id": feedback_id,
                "incident_id": incident_id,
                "created_at": created_at,
                "event_type": "retain_success",
                "document_id": f"fixmemory-feedback-{feedback_id}",
                "content": "Live contract test memory event",
                "metadata": {"test": "live-supabase"},
                "status": "synced",
                "error": None,
            }
        )
        cleanup_ids.append(("fixmemory_memory_events", event_id))
        assert event["metadata"] == {"test": "live-supabase"}

        fetched_incident = await storage.get_incident(incident_id)
        assert fetched_incident is not None and fetched_incident["title"].startswith("Live Supabase contract test")
        analyses = await storage.list_analyses(incident_id)
        assert [row["id"] for row in analyses] == [analysis_id]
        feedback_rows = await storage.list_feedback_for_incident(incident_id)
        assert [row["id"] for row in feedback_rows] == [feedback_id]
        events = await storage.list_memory_events(limit=200)
        assert any(row["id"] == event_id for row in events)
        print(
            f"supabase live roundtrip ok: incident={incident_id} analysis={analysis_id} "
            f"feedback={feedback_id} event={event_id}"
        )
    finally:
        # Delete test rows with the service role key. Child rows go first.
        delete_order = ["fixmemory_memory_events", "fixmemory_feedback", "fixmemory_analyses", "fixmemory_incidents"]
        by_table = {table: record_id for table, record_id in cleanup_ids}
        async with httpx.AsyncClient(
            base_url=settings.supabase_url.rstrip("/"),
            headers={
                "apikey": settings.supabase_service_key,
                "Authorization": f"Bearer {settings.supabase_service_key}",
                "User-Agent": settings.user_agent,
            },
            timeout=20.0,
        ) as http:
            for table in delete_order:
                if table not in by_table:
                    continue
                response = await http.delete(f"/rest/v1/{table}", params={"id": f"eq.{by_table[table]}"})
                assert response.status_code < 300, f"cleanup delete failed for {table}: HTTP {response.status_code}"
        await storage.close()
