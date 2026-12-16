import copy
import json

from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import DEFAULT_ANALYSIS, FakeGroq, FakeHindsight, SAMPLE_INCIDENT, success_memory


def test_analyze_with_memory_returns_evidence_and_saves_records(client, fake_hindsight, fake_groq, analyze_payload):
    fake_hindsight.recall_results = [success_memory("mem-success-1")]
    response = client.post("/api/incidents/analyze", json=analyze_payload)
    assert response.status_code == 200, response.text
    data = response.json()

    assert data["mode"] == "with_hindsight"
    assert data["use_memory"] is True
    assert data["memory_used"] is True
    assert len(data["evidence"]) == 1
    evidence = data["evidence"][0]
    assert evidence["id"] == "mem-success-1"
    assert evidence["outcome"] == "verified_success"
    assert evidence["compatibility"] == "exact"
    assert evidence["score"] == 0.91
    assert evidence["relevance_reason"]
    assert data["cited_memory_ids"] == ["mem-success-1"]
    assert data["guardrail"]["triggered"] is False
    assert data["recommended_fix"]["title"] == DEFAULT_ANALYSIS["recommended_fix"]["title"]
    assert data["llm"]["model"] == "openai/gpt-oss-120b"
    assert data["llm"]["usage"]["total_tokens"] == 700
    assert data["timings"]["recall_ms"] >= 0
    assert data["timings"]["total_ms"] >= 0
    assert data["redacted_count"] == 0

    recall_request = [r for r in fake_hindsight.requests if r.url.path.endswith("/memories/recall")][0]
    recall_body = json.loads(recall_request.content)
    assert "tags" not in recall_body
    assert "payments-api" in recall_body["query"]

    detail_response = client.get(f"/api/incidents/{data['incident_id']}")
    assert detail_response.status_code == 200
    detail = detail_response.json()
    assert detail["incident"]["title"] == SAMPLE_INCIDENT["title"]
    assert len(detail["analyses"]) == 1
    assert detail["analyses"][0]["result"]["analysis_id"] == data["analysis_id"]
    assert detail["feedback"] == []


def test_analyze_without_memory_skips_recall(client, fake_hindsight, analyze_payload):
    analyze_payload["use_memory"] = False
    response = client.post("/api/incidents/analyze", json=analyze_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["mode"] == "without_hindsight"
    assert data["memory_used"] is False
    assert data["evidence"] == []
    assert data["cited_memory_ids"] == []
    assert fake_hindsight.calls["recall"] == 0


def test_unknown_citation_is_removed(client, fake_hindsight, fake_groq, analyze_payload):
    fake_hindsight.recall_results = [success_memory("mem-success-1")]
    output = copy.deepcopy(DEFAULT_ANALYSIS)
    output["cited_memory_ids"] = ["mem-success-1", "mem-hallucinated-999"]
    fake_groq.queue(output)
    response = client.post("/api/incidents/analyze", json=analyze_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["cited_memory_ids"] == ["mem-success-1"]
    assert any("Removed 1 citation" in warning for warning in data["warnings"])


def test_all_citations_removed_when_no_evidence(client, fake_hindsight, fake_groq, analyze_payload):
    fake_hindsight.recall_results = []
    output = copy.deepcopy(DEFAULT_ANALYSIS)
    output["cited_memory_ids"] = ["mem-imaginary"]
    fake_groq.queue(output)
    response = client.post("/api/incidents/analyze", json=analyze_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["mode"] == "hindsight_no_match"
    assert data["memory_used"] is False
    assert data["cited_memory_ids"] == []
    assert any("no relevant memory" in warning.lower() for warning in data["warnings"])


def test_recall_failure_degrades_analysis(client, fake_hindsight, fake_groq, analyze_payload):
    fake_hindsight.fail_recall = True
    response = client.post("/api/incidents/analyze", json=analyze_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["mode"] == "hindsight_unavailable"
    assert data["memory_used"] is False
    assert data["evidence"] == []
    assert any("Memory recall was unavailable" in warning for warning in data["warnings"])
    assert "upstream recall explosion" not in " ".join(data["warnings"])
    assert fake_hindsight.calls["recall"] == 3
    assert data["recommended_fix"] is not None


def test_missing_hindsight_key_runs_degraded_without_network(settings, analyze_payload):
    no_key = settings.model_copy(update={"hindsight_api_key": ""})
    fake_hindsight = FakeHindsight()
    fake_groq = FakeGroq()
    app = create_app(no_key, hindsight_transport=fake_hindsight.transport, groq_transport=fake_groq.transport)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/api/incidents/analyze", json=analyze_payload)
        assert response.status_code == 200
        data = response.json()
        assert data["mode"] == "hindsight_unavailable"
        assert data["memory_used"] is False
        assert any("not configured" in warning for warning in data["warnings"])
        assert fake_hindsight.requests == []


def test_guardrail_blocks_failed_fix_in_api_flow(client, fake_hindsight, fake_groq, analyze_payload):
    failed = success_memory("mem-failed-exact")
    failed["metadata"]["outcome"] = "verified_failed"
    failed["metadata"]["solution_title"] = "Increase pg pool max to 100 and restart the API pods"
    failed["metadata"]["solution_summary"] = "Set pg pool max to 100 in the pool config and restart the API pods."
    failed["metadata"]["solution_steps"] = "Edit pool config max 100 | Restart API pods"
    fake_hindsight.recall_results = [failed]
    output = copy.deepcopy(DEFAULT_ANALYSIS)
    output["recommended_fix"] = {
        "title": "Increase pg pool max to 100 and restart the API pods",
        "summary": "Set pg pool max to 100 in the pool config and restart the API pods.",
        "steps": ["Edit pool config max 100", "Restart API pods"],
        "commands": [],
        "verification": [],
    }
    output["alternative_fixes"] = [
        {
            "title": "Release the client in finally",
            "summary": "Wrap queries in try/finally and call client.release().",
            "steps": ["Use try/finally", "Call client.release()", "Set idleTimeoutMillis to 10000"],
            "when_to_use": "Always",
            "memory_id": None,
        }
    ]
    output["cited_memory_ids"] = ["mem-failed-exact"]
    fake_groq.queue(output)
    response = client.post("/api/incidents/analyze", json=analyze_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["guardrail"]["triggered"] is True
    assert data["guardrail"]["withheld"] is False
    assert data["recommended_fix"]["title"] == "Release the client in finally"
    assert any(item["memory_id"] == "mem-failed-exact" for item in data["avoided_solutions"])
    detail = client.get(f"/api/incidents/{data['incident_id']}").json()
    assert detail["analyses"][0]["result"]["guardrail"]["triggered"] is True


def test_groq_failure_returns_safe_502(client, fake_hindsight, fake_groq, analyze_payload):
    fake_groq.fail_status = 401
    response = client.post("/api/incidents/analyze", json=analyze_payload)
    assert response.status_code == 502
    body = response.json()
    assert body["error"]["code"] == "llm_error"
    assert "API key" in body["error"]["message"]
    assert "upstream secret failure detail" not in response.text
    assert "gsk_" not in response.text


def test_secrets_never_reach_upstreams(client, fake_hindsight, fake_groq, analyze_payload):
    fake_hindsight.recall_results = [success_memory("mem-success-1")]
    incident = analyze_payload["incident"]
    incident["error_logs"] = (
        "FATAL Error: timeout exceeded when trying to connect hsk_secretkey1234567890\n"
        "password=topsecret123 for dev@example.com\n"
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoieCJ9.abcdefghijklmno"
    )
    response = client.post("/api/incidents/analyze", json=analyze_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["redacted_count"] >= 3
    assert "hsk_secretkey" not in data["analyzed_incident"]["error_logs"]
    assert "topsecret123" not in data["analyzed_incident"]["error_logs"]
    assert "dev@example.com" not in data["analyzed_incident"]["error_logs"]

    for request in fake_hindsight.requests + fake_groq.requests:
        payload_text = request.content.decode("utf-8", errors="replace")
        assert "hsk_secretkey1234567890" not in payload_text
        assert "topsecret123" not in payload_text
        assert "dev@example.com" not in payload_text
        assert "eyJhbGciOiJIUzI1NiJ9" not in payload_text

    stored = client.get(f"/api/incidents/{data['incident_id']}").json()["incident"]
    assert "hsk_secretkey" not in stored["error_logs"]
    assert "topsecret123" not in stored["error_logs"]
