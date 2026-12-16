import json

from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import SAMPLE_INCIDENT, success_memory


def analyze(client, fake_hindsight) -> str:
    fake_hindsight.recall_results = [success_memory("mem-success-1")]
    response = client.post("/api/incidents/analyze", json={"incident": dict(SAMPLE_INCIDENT), "use_memory": True})
    assert response.status_code == 200, response.text
    return response.json()["incident_id"]


def test_feedback_requires_human_verification(client, fake_hindsight):
    incident_id = analyze(client, fake_hindsight)
    response = client.post(
        f"/api/incidents/{incident_id}/feedback",
        json={"outcome": "success", "verified": False, "notes": "looks fine"},
    )
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert "Human verification" in body["error"]["message"]
    assert fake_hindsight.calls["retain"] == 0


def test_success_feedback_is_retained_with_metadata(client, fake_hindsight):
    incident_id = analyze(client, fake_hindsight)
    response = client.post(
        f"/api/incidents/{incident_id}/feedback",
        json={
            "outcome": "success",
            "verified": True,
            "applied_fix": "Released the pg client in a finally block and set idleTimeoutMillis to 10000.",
            "notes": "pool.waitingCount stayed at 0 after the change",
            "developer": "On-call SRE",
        },
    )
    assert response.status_code == 201, response.text
    data = response.json()
    feedback = data["feedback"]
    assert feedback["hindsight_synced"] is True
    assert feedback["sync_error"] is None
    assert data["memory_event"]["event_type"] == "retain_success"
    assert data["memory_event"]["status"] == "synced"
    assert fake_hindsight.calls["retain"] == 1

    item = fake_hindsight.retain_payloads[0]["items"][0]
    metadata = item["metadata"]
    assert item["document_id"] == f"fixmemory-feedback-{feedback['id']}"
    assert metadata["outcome"] == "verified_success"
    assert metadata["service"] == "payments-api"
    assert metadata["version"] == "18.17.0"
    assert metadata["environment"] == "production"
    assert metadata["feedback_id"] == feedback["id"]
    assert metadata["incident_id"] == incident_id
    assert "Release the pg client in a finally block" in metadata["solution_title"]
    assert all(isinstance(value, str) for value in metadata.values())
    assert item["observation_scopes"] == "shared"
    assert item["context"] == "verified incident resolution record"
    assert "outcome:verified_success" in item["tags"]
    assert "VERIFIED_SUCCESS" in item["content"]
    assert "timeout exceeded" in item["content"]

    detail = client.get(f"/api/incidents/{incident_id}").json()
    assert len(detail["feedback"]) == 1
    assert detail["feedback"][0]["outcome"] == "success"
    assert detail["feedback"][0]["hindsight_synced"] is True


def test_failed_feedback_requires_note_and_is_retained_as_failed(client, fake_hindsight):
    incident_id = analyze(client, fake_hindsight)
    short = client.post(
        f"/api/incidents/{incident_id}/feedback",
        json={"outcome": "failed", "verified": True, "notes": "no"},
    )
    assert short.status_code == 422
    assert fake_hindsight.calls["retain"] == 0

    response = client.post(
        f"/api/incidents/{incident_id}/feedback",
        json={
            "outcome": "failed",
            "verified": True,
            "applied_fix": "Set pg pool max to 100 and restarted the API pods.",
            "notes": "Timeouts got worse because the client leak was still present.",
            "developer": "On-call SRE",
        },
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["feedback"]["hindsight_synced"] is True
    item = fake_hindsight.retain_payloads[0]["items"][0]
    assert item["metadata"]["outcome"] == "verified_failed"
    assert item["metadata"]["failure_notes"] == "Timeouts got worse because the client leak was still present."
    assert item["context"] == "verified failed-fix record"
    assert "VERIFIED_FAILED" in item["content"]
    assert "outcome:verified_failed" in item["tags"]


def test_retain_failure_is_saved_pending_and_retry_is_idempotent(client, fake_hindsight):
    incident_id = analyze(client, fake_hindsight)
    fake_hindsight.fail_retain = True
    response = client.post(
        f"/api/incidents/{incident_id}/feedback",
        json={"outcome": "success", "verified": True, "notes": "Fixed", "developer": "Dev"},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    feedback = data["feedback"]
    assert feedback["hindsight_synced"] is False
    assert feedback["sync_error"]
    assert "upstream retain explosion" not in feedback["sync_error"]
    assert data["memory_event"]["event_type"] == "retain_failed"
    assert data["memory_event"]["status"] == "pending"
    first_document_id = fake_hindsight.retain_payloads[0]["items"][0]["document_id"]

    stats = client.get("/api/memory/stats").json()
    assert stats["pending_sync"] == 1
    assert stats["verified_success"] == 1

    fake_hindsight.fail_retain = False
    retry = client.post(f"/api/feedback/{feedback['id']}/retry")
    assert retry.status_code == 200
    retry_data = retry.json()
    assert retry_data["feedback"]["hindsight_synced"] is True
    assert retry_data["feedback"]["sync_error"] is None
    assert retry_data["memory_event"]["event_type"] == "retain_success"
    assert fake_hindsight.retain_payloads[1]["items"][0]["document_id"] == first_document_id

    events = client.get("/api/memory/events").json()
    event_types = [event["event_type"] for event in events["items"]]
    assert "retain_failed" in event_types
    assert "retain_success" in event_types

    retain_calls_before = fake_hindsight.calls["retain"]
    again = client.post(f"/api/feedback/{feedback['id']}/retry")
    assert again.status_code == 200
    assert "already stored" in again.json()["message"]
    assert fake_hindsight.calls["retain"] == retain_calls_before


def test_feedback_for_unknown_incident_returns_404(client):
    response = client.post(
        "/api/incidents/00000000-0000-0000-0000-000000000000/feedback",
        json={"outcome": "success", "verified": True},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_feedback_without_hindsight_key_is_pending_then_recovers(settings):
    no_key = settings.model_copy(update={"hindsight_api_key": ""})
    from tests.conftest import FakeGroq, FakeHindsight

    fake_hindsight = FakeHindsight()
    fake_groq = FakeGroq()
    app = create_app(no_key, hindsight_transport=fake_hindsight.transport, groq_transport=fake_groq.transport)
    with TestClient(app, raise_server_exceptions=False) as client:
        incident_id = analyze(client, fake_hindsight)
        response = client.post(
            f"/api/incidents/{incident_id}/feedback",
            json={"outcome": "success", "verified": True, "notes": "Fixed", "developer": "Dev"},
        )
        assert response.status_code == 201
        data = response.json()
        feedback = data["feedback"]
        assert feedback["hindsight_synced"] is False
        assert "HINDSIGHT_API_KEY" in feedback["sync_error"]
        assert fake_hindsight.calls["retain"] == 0

        # Simulate the operator adding the key to the running service, then retry.
        app.state.hindsight.settings.hindsight_api_key = "hsk_added_later_key_for_tests"
        retry = client.post(f"/api/feedback/{feedback['id']}/retry")
        assert retry.status_code == 200
        assert retry.json()["feedback"]["hindsight_synced"] is True
        assert fake_hindsight.calls["retain"] == 1
