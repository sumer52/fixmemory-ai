import json

from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import SAMPLE_INCIDENT, FakeGroq, FakeHindsight, success_memory


def test_health_and_config_expose_no_secrets(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["hindsight"]["configured"] is True
    assert body["groq"]["configured"] is True
    assert body["storage"]["backend"] == "sqlite"

    config = client.get("/api/config")
    assert config.status_code == 200
    data = config.json()
    assert data["hindsight_configured"] is True
    assert data["groq_model"] == "openai/gpt-oss-120b"
    assert data["hindsight_bank_id"] == "test-bank"
    text = config.text
    for secret in ("hsk_test_key", "gsk_test_key", "supabase_service_key"):
        assert secret not in text


def test_security_headers_present(client):
    response = client.get("/api/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"


def test_validation_errors_return_safe_shape(client):
    bad_cases = [
        {"incident": {**SAMPLE_INCIDENT, "title": "x"}, "use_memory": True},
        {"incident": {**SAMPLE_INCIDENT, "environment": "moon"}, "use_memory": True},
        {"incident": {**SAMPLE_INCIDENT, "description": "", "error_logs": ""}, "use_memory": True},
        {"incident": {**SAMPLE_INCIDENT, "error_logs": "E" * 20001}, "use_memory": True},
        {"incident": {**SAMPLE_INCIDENT, "severity": "urgent"}, "use_memory": True},
    ]
    for payload in bad_cases:
        response = client.post("/api/incidents/analyze", json=payload)
        assert response.status_code == 422, payload
        body = response.json()
        assert body["error"]["code"] == "validation_error"
        assert body["error"]["message"]
        assert isinstance(body["error"]["details"], list)


def test_missing_body_or_fields_return_422(client):
    assert client.post("/api/incidents/analyze", json={}).status_code == 422
    assert client.post("/api/incidents/analyze", json={"incident": {"title": "Database timeout"}}).status_code == 422


def test_unknown_incident_and_unknown_route_return_404(client):
    missing = client.get("/api/incidents/does-not-exist")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"
    route = client.get("/api/nope")
    assert route.status_code == 404
    assert route.json()["error"]["code"] == "not_found"


def test_incidents_list_after_analysis_hides_logs(client, fake_hindsight):
    fake_hindsight.recall_results = [success_memory("mem-1")]
    created = client.post("/api/incidents/analyze", json={"incident": dict(SAMPLE_INCIDENT), "use_memory": True})
    assert created.status_code == 200
    incident_id = created.json()["incident_id"]

    listing = client.get("/api/incidents?limit=5").json()
    assert listing["count"] == 1
    item = listing["items"][0]
    assert item["id"] == incident_id
    assert item["title"] == SAMPLE_INCIDENT["title"]
    assert item["service"] == "payments-api"
    assert "error_logs" not in item
    assert "description" not in item


def test_rate_limit_returns_429_but_health_stays_open(settings):
    limited = settings.model_copy(update={"rate_limit_per_minute": 2})
    fake_hindsight = FakeHindsight()
    app = create_app(limited, hindsight_transport=fake_hindsight.transport, groq_transport=FakeGroq().transport)
    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.get("/api/config").status_code == 200
        assert client.get("/api/config").status_code == 200
        blocked = client.get("/api/config")
        assert blocked.status_code == 429
        assert blocked.json()["error"]["code"] == "rate_limited"
        assert blocked.headers["retry-after"] == "30"
        assert client.get("/api/health").status_code == 200


def test_datasets_and_samples_are_empty_without_data(client):
    datasets = client.get("/api/benchmark/datasets").json()
    assert datasets["history"]["available"] is False
    assert datasets["evaluation"]["available"] is False
    samples = client.get("/api/demo/samples").json()
    assert samples["items"] == []


def test_benchmark_latest_reports_not_run(client):
    body = client.get("/api/benchmark/latest").json()
    assert body["status"] == "not_run"
    assert body["report"] is None
