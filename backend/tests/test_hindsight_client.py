import json

import httpx
import pytest

from app.errors import HindsightError, NotConfiguredError
from app.services.hindsight import HindsightClient
from tests.conftest import FakeHindsight


def make_client(settings, fake: FakeHindsight) -> HindsightClient:
    return HindsightClient(settings, transport=httpx.MockTransport(fake.handler))


async def test_ensure_bank_uses_put_once(settings):
    fake = FakeHindsight()
    client = make_client(settings, fake)
    await client.ensure_bank("my-bank")
    await client.ensure_bank("my-bank")
    assert fake.calls["put"] == 1
    request = fake.requests[0]
    assert request.method == "PUT"
    assert request.url.path == "/v1/default/banks/my-bank"
    assert request.headers["authorization"] == "Bearer hsk_test_key_only_for_tests"
    assert request.headers["user-agent"] == "FixMemoryAI/1.0"
    body = json.loads(request.content)
    assert body["name"] == "my-bank"
    assert "mission" in body and "retain_mission" in body
    await client.aclose()


async def test_retain_sends_expected_shape(settings):
    fake = FakeHindsight()
    client = make_client(settings, fake)
    item = {
        "content": "Verified lesson",
        "context": "verified incident resolution record",
        "timestamp": "2026-12-16T10:00:00Z",
        "metadata": {"outcome": "verified_success", "version": "18.17.0"},
        "tags": ["fixmemory"],
        "document_id": "fixmemory-feedback-123",
        "observation_scopes": "shared",
    }
    result = await client.retain("my-bank", [item])
    assert result["success"] is True
    assert result["items_count"] == 1
    assert result["usage"]["total_tokens"] == 150
    assert fake.calls["put"] == 1
    body = fake.retain_payloads[0]
    assert body["async"] is False
    assert body["items"][0]["document_id"] == "fixmemory-feedback-123"
    assert all(isinstance(value, str) for value in body["items"][0]["metadata"].values())
    await client.aclose()


async def test_recall_request_has_no_tag_filter_and_parses_results(settings):
    fake = FakeHindsight()
    fake.recall_results = [
        {
            "id": "mem-42",
            "text": "Release the client in finally.",
            "type": "world",
            "context": "verified incident resolution record",
            "metadata": {"outcome": "verified_success", "version": "18.17.0", "empty": None},
            "tags": ["fixmemory"],
            "mentioned_at": "2026-12-01T10:00:00Z",
            "document_id": "doc-1",
            "scores": {"final": 0.88, "reranker": 0.7, "semantic": 0.6, "keyword": 1.1},
        }
    ]
    client = make_client(settings, fake)
    result = await client.recall("my-bank", "payments-api pool timeout")
    assert fake.calls["recall"] == 1
    body = json.loads(fake.requests[-1].content)
    assert body["query"] == "payments-api pool timeout"
    assert body["budget"] == "mid"
    assert body["max_tokens"] == 4000
    assert "tags" not in body
    assert fake.requests[-1].url.path == "/v1/default/banks/my-bank/memories/recall"
    item = result["results"][0]
    assert item["id"] == "mem-42"
    assert item["metadata"]["outcome"] == "verified_success"
    assert "empty" not in item["metadata"]
    assert item["scores"]["final"] == 0.88
    assert item["score"] == 0.88
    await client.aclose()


async def test_reflect_sends_facts_object_and_parses_response(settings):
    fake = FakeHindsight()
    schema = {"type": "object", "properties": {"summary": {"type": "string"}}, "required": ["summary"]}
    client = make_client(settings, fake)
    result = await client.reflect("my-bank", "What patterns repeat?", response_schema=schema)
    body = json.loads(fake.requests[-1].content)
    assert body["include"] == {"facts": {}}
    assert body["response_schema"] == schema
    assert body["budget"] == "mid"
    assert result["structured_output"]["recurring_patterns"][0]["title"] == "Postgres pool exhaustion"
    assert result["based_on"]["memories"][0]["id"] == "mem-1"
    assert result["usage"]["total_tokens"] == 1020
    await client.aclose()


async def test_missing_key_raises_not_configured_without_network(settings):
    no_key = settings.model_copy(update={"hindsight_api_key": ""})
    fake = FakeHindsight()
    client = HindsightClient(no_key, transport=httpx.MockTransport(fake.handler))
    assert client.configured is False
    with pytest.raises(NotConfiguredError) as error:
        await client.recall("my-bank", "query")
    assert "HINDSIGHT_API_KEY" in error.value.message
    assert fake.requests == []
    await client.aclose()


async def test_401_is_not_retried_and_hides_upstream_body(settings):
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        return httpx.Response(401, json={"detail": "raw upstream body should not leak hsk_secretvalue123"})

    client = HindsightClient(settings, transport=httpx.MockTransport(handler))
    with pytest.raises(HindsightError) as error:
        await client.recall("my-bank", "query")
    assert attempts["count"] == 1
    assert "401" in error.value.message
    assert "hsk_secretvalue123" not in error.value.message
    assert error.value.upstream_status == 401
    await client.aclose()


async def test_500_is_retried_then_raises(settings):
    fake = FakeHindsight()
    fake.fail_recall = True
    fake.recall_status = 500
    client = make_client(settings, fake)
    with pytest.raises(HindsightError) as error:
        await client.recall("my-bank", "query")
    assert fake.calls["recall"] == 3  # one try + two retries
    assert "upstream recall explosion" not in error.value.message
    await client.aclose()


async def test_429_is_retried_then_succeeds(settings):
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "PUT":
            return httpx.Response(200, json={"bank_id": "my-bank"})
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(429, json={"detail": "slow down"})
        return httpx.Response(200, json={"results": []})

    client = HindsightClient(settings, transport=httpx.MockTransport(handler))
    result = await client.recall("my-bank", "query")
    assert attempts["count"] == 2
    assert result["results"] == []
    await client.aclose()


async def test_invalid_json_raises_safe_error(settings):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "PUT":
            return httpx.Response(200, json={"bank_id": "my-bank"})
        return httpx.Response(200, content=b"<html>not json</html>")

    client = HindsightClient(settings, transport=httpx.MockTransport(handler))
    with pytest.raises(HindsightError) as error:
        await client.recall("my-bank", "query")
    assert "invalid response" in error.value.message.lower()
    await client.aclose()


async def test_wait_for_operation_polls_until_completed(settings):
    statuses = iter(["pending", "processing", "completed"])
    seen_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_paths.append(request.url.path)
        if request.method == "PUT":
            return httpx.Response(200, json={"bank_id": "my-bank"})
        return httpx.Response(200, json={"operation_id": "op-1", "status": next(statuses)})

    client = HindsightClient(settings, transport=httpx.MockTransport(handler))
    result = await client.wait_for_operation("my-bank", "op-1", timeout=5, initial_interval=0.01, max_interval=0.02)
    assert result["status"] == "completed"
    assert result["polls"] == 3
    assert seen_paths[-1] == "/v1/default/banks/my-bank/operations/op-1"
    await client.aclose()


async def test_wait_for_operation_raises_safe_error_on_failure(settings):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "PUT":
            return httpx.Response(200, json={"bank_id": "my-bank"})
        return httpx.Response(
            200, json={"operation_id": "op-2", "status": "failed", "error_message": "raw secret hsk_leak"}
        )

    client = HindsightClient(settings, transport=httpx.MockTransport(handler))
    with pytest.raises(HindsightError) as error:
        await client.wait_for_operation("my-bank", "op-2", timeout=2, initial_interval=0.01)
    assert "failed" in error.value.message.lower()
    assert "hsk_leak" not in error.value.message
    await client.aclose()


async def test_wait_for_operation_times_out_safely(settings):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "PUT":
            return httpx.Response(200, json={"bank_id": "my-bank"})
        return httpx.Response(200, json={"operation_id": "op-3", "status": "processing"})

    client = HindsightClient(settings, transport=httpx.MockTransport(handler))
    with pytest.raises(HindsightError) as error:
        await client.wait_for_operation("my-bank", "op-3", timeout=0.05, initial_interval=0.01, max_interval=0.01)
    assert "did not finish" in error.value.message
    assert error.value.status_code == 504
    await client.aclose()


async def test_wait_for_recall_polls_until_match(settings):
    calls = {"recall": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "PUT":
            return httpx.Response(200, json={"bank_id": "my-bank"})
        calls["recall"] += 1
        if calls["recall"] < 3:
            return httpx.Response(200, json={"results": []})
        return httpx.Response(200, json={"results": [{"id": "mem-9", "text": "x", "metadata": {"feedback_id": "f-1"}}]})

    client = HindsightClient(settings, transport=httpx.MockTransport(handler))
    result = await client.wait_for_recall(
        "my-bank",
        "query",
        match=lambda results: any(r.get("metadata", {}).get("feedback_id") == "f-1" for r in results),
        timeout=5,
        initial_interval=0.01,
        max_interval=0.02,
    )
    assert result["ready"] is True
    assert result["attempts"] == 3
    assert result["results"][0]["id"] == "mem-9"
    await client.aclose()


async def test_wait_for_recall_returns_not_ready_on_timeout(settings):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "PUT":
            return httpx.Response(200, json={"bank_id": "my-bank"})
        return httpx.Response(200, json={"results": []})

    client = HindsightClient(settings, transport=httpx.MockTransport(handler))
    result = await client.wait_for_recall(
        "my-bank", "query", match=lambda results: bool(results), timeout=0.05, initial_interval=0.01, max_interval=0.02
    )
    assert result["ready"] is False
    assert result["results"] == []
    assert result["attempts"] >= 1
    await client.aclose()


async def test_halts_protect_timeout(settings):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "PUT":
            return httpx.Response(200, json={"bank_id": "my-bank"})
        raise httpx.ReadTimeout("timeout", request=request)

    client = HindsightClient(settings, transport=httpx.MockTransport(handler))
    with pytest.raises(HindsightError) as error:
        await client.recall("my-bank", "query")
    assert "did not respond in time" in error.value.message
    await client.aclose()
