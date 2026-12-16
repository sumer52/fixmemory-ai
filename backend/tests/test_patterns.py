import json

from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import FakeGroq, FakeHindsight


def test_reflect_returns_structured_patterns_and_sources(client, fake_hindsight):
    response = client.post("/api/patterns/reflect", json={"focus": "database connection errors"})
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["structured_output_available"] is True
    assert report["summary"]
    assert report["recurring_patterns"][0]["title"] == "Postgres pool exhaustion"
    assert report["recurring_patterns"][0]["recommended_action"]
    assert report["lessons"] == ["Release database clients in finally blocks."]
    assert report["risky_fixes"] == ["Raising pool max without fixing the leak."]
    assert report["sources"][0]["id"] == "mem-1"
    assert report["bank_id"] == "test-bank"
    assert report["focus"] == "database connection errors"
    assert report["usage"]["total_tokens"] == 1020

    request = [r for r in fake_hindsight.requests if r.url.path.endswith("/reflect")][0]
    body = json.loads(request.content)
    assert body["include"] == {"facts": {}}
    assert "response_schema" in body
    assert body["response_schema"]["properties"]["recurring_patterns"]["type"] == "array"
    assert "Focus for this report: database connection errors" in body["query"]


def test_latest_pattern_report_is_saved(client):
    empty = client.get("/api/patterns/latest").json()
    assert empty["status"] == "none"
    assert empty["report"] is None

    created = client.post("/api/patterns/reflect", json={}).json()
    latest = client.get("/api/patterns/latest").json()
    assert latest["status"] == "ok"
    assert latest["report"]["id"] == created["id"]
    assert latest["report"]["recurring_patterns"][0]["title"] == "Postgres pool exhaustion"


def test_reflect_without_structured_output_does_not_invent_patterns(client, fake_hindsight):
    fake_hindsight.reflect_response = {
        "text": "Only raw text came back.",
        "structured_output": None,
        "structured_output_error": "extraction failed",
        "based_on": {"memories": []},
        "usage": {"total_tokens": 10},
    }
    report = client.post("/api/patterns/reflect", json={}).json()
    assert report["structured_output_available"] is False
    assert report["recurring_patterns"] == []
    assert report["lessons"] == []
    assert report["text"] == "Only raw text came back."
    assert any("no structured output" in warning.lower() for warning in report["warnings"])
    assert any("extraction failed" in warning for warning in report["warnings"])


def test_reflect_upstream_failure_returns_safe_502(client, fake_hindsight):
    fake_hindsight.fail_reflect = True
    response = client.post("/api/patterns/reflect", json={})
    assert response.status_code == 502
    body = response.json()
    assert body["error"]["code"] == "hindsight_error"
    assert "upstream reflect explosion" not in response.text


def test_reflect_without_key_returns_503(settings):
    no_key = settings.model_copy(update={"hindsight_api_key": ""})
    fake_hindsight = FakeHindsight()
    app = create_app(no_key, hindsight_transport=fake_hindsight.transport, groq_transport=FakeGroq().transport)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/api/patterns/reflect", json={})
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "not_configured"
        assert fake_hindsight.requests == []
