"""API documentation contract tests and historical memory retrieval tests."""

from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import FakeGroq, FakeHindsight, success_memory

EXPECTED_API_ROUTES = {
    "/api/health": {"get"},
    "/api/config": {"get"},
    "/api/incidents/analyze": {"post"},
    "/api/incidents": {"get"},
    "/api/incidents/{incident_id}": {"get"},
    "/api/incidents/{incident_id}/feedback": {"post"},
    "/api/feedback/{feedback_id}/retry": {"post"},
    "/api/memory/events": {"get"},
    "/api/memory/stats": {"get"},
    "/api/memory/recall": {"post"},
    "/api/memory/seed": {"post"},
    "/api/patterns/reflect": {"post"},
    "/api/patterns/latest": {"get"},
    "/api/benchmark/run": {"post"},
    "/api/benchmark/latest": {"get"},
    "/api/benchmark/datasets": {"get"},
    "/api/demo/samples": {"get"},
}


def test_openapi_schema_and_docs_are_complete(client):
    schema_response = client.get("/openapi.json")
    assert schema_response.status_code == 200
    schema = schema_response.json()
    info = schema["info"]
    assert info["title"]
    assert info["version"]
    assert "Hindsight" in info["description"] and "error" in info["description"].lower()
    tag_names = {tag["name"] for tag in schema.get("tags", [])}
    assert {"System", "Incidents", "Feedback", "Memory", "Patterns", "Benchmark", "Demo"} <= tag_names

    paths = schema["paths"]
    for path, methods in EXPECTED_API_ROUTES.items():
        assert path in paths, f"missing OpenAPI path {path}"
        for method in methods:
            assert method in paths[path], f"missing {method.upper()} {path}"
            operation = paths[path][method]
            assert operation.get("summary"), f"missing summary for {method.upper()} {path}"
            assert operation.get("description"), f"missing description for {method.upper()} {path}"
            assert operation.get("tags"), f"missing tag for {method.upper()} {path}"
            assert operation.get("responses"), f"missing responses for {method.upper()} {path}"

    # Input models must be documented with their validation constraints.
    feedback_schema = schema["components"]["schemas"]["FeedbackInput"]
    assert "outcome" in feedback_schema["properties"]
    recall_schema = schema["components"]["schemas"]["RecallRequest"]
    assert recall_schema["properties"]["query"]["maxLength"] == 2000

    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "swagger" in docs.text.lower()


def test_memory_recall_returns_ranked_historical_evidence(client, fake_hindsight):
    success = success_memory("mem-success-1")
    failed = success_memory("mem-failed-1")
    failed["text"] = "Increasing pg pool max to 100 and restarting pods did not stop the timeouts."
    failed["metadata"]["outcome"] = "verified_failed"
    failed["metadata"]["solution_title"] = "Increase pg pool max to 100 and restart API pods"
    failed["metadata"]["failure_notes"] = "Timeouts continued because the client leak was still present."
    fake_hindsight.recall_results = [failed, success]

    response = client.post(
        "/api/memory/recall",
        json={
            "query": "payments-api database timeouts after deploy",
            "service": "payments-api",
            "version": "18.17.0",
            "environment": "production",
            "limit": 4,
            "budget": "low",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["count"] == 2
    assert body["raw_count"] == 2
    assert body["bank_id"] == "test-bank"
    assert body["context"] == {"service": "payments-api", "version": "18.17.0", "environment": "production"}
    assert body["latency_ms"] >= 0
    assert body["warnings"] == []
    items = body["items"]
    assert {item["id"] for item in items} == {"mem-success-1", "mem-failed-1"}
    by_id = {item["id"]: item for item in items}
    assert by_id["mem-success-1"]["outcome"] == "verified_success"
    assert by_id["mem-success-1"]["compatibility"] == "exact"
    assert by_id["mem-success-1"]["relevance_reason"]
    assert by_id["mem-failed-1"]["outcome"] == "verified_failed"
    assert by_id["mem-failed-1"]["failure_notes"]

    recall_request = [r for r in fake_hindsight.requests if r.url.path.endswith("/memories/recall")][0]
    assert b'"budget":"low"' in recall_request.content
    assert fake_hindsight.calls["recall"] == 1


def test_memory_recall_without_matches_returns_warning(client, fake_hindsight):
    fake_hindsight.recall_results = []
    response = client.post("/api/memory/recall", json={"query": "unknown incident description"})
    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["count"] == 0
    assert body["warnings"]


def test_memory_recall_validates_input(client, fake_hindsight):
    bad_bodies = [
        {"query": "x"},
        {"query": "valid query", "limit": 99},
        {"query": "valid query", "environment": "moon"},
        {},
    ]
    for payload in bad_bodies:
        response = client.post("/api/memory/recall", json=payload)
        assert response.status_code == 422, payload
        body = response.json()
        assert body["error"]["code"] == "validation_error"
        assert body["error"]["details"]
    assert fake_hindsight.calls["recall"] == 0


def test_memory_recall_upstream_failure_returns_safe_502(client, fake_hindsight):
    fake_hindsight.fail_recall = True
    response = client.post("/api/memory/recall", json={"query": "payments-api timeouts"})
    assert response.status_code == 502
    body = response.json()
    assert body["error"]["code"] == "hindsight_error"
    assert "upstream recall explosion" not in response.text
    assert fake_hindsight.calls["recall"] == 3


def test_memory_recall_without_hindsight_key_returns_503(settings):
    no_key = settings.model_copy(update={"hindsight_api_key": ""})
    fake_hindsight = FakeHindsight()
    app = create_app(no_key, hindsight_transport=fake_hindsight.transport, groq_transport=FakeGroq().transport)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/api/memory/recall", json={"query": "payments-api timeouts"})
        assert response.status_code == 503
        body = response.json()
        assert body["error"]["code"] == "not_configured"
        assert "HINDSIGHT_API_KEY" in body["error"]["message"]
        assert fake_hindsight.requests == []
