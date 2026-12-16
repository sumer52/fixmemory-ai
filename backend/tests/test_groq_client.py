import json

import httpx
import pytest

from app.errors import GroqError, NotConfiguredError
from app.services.llm import GroqClient
from tests.conftest import FakeGroq


def make_client(settings, fake: FakeGroq) -> GroqClient:
    return GroqClient(settings, transport=httpx.MockTransport(fake.handler))


async def test_generate_json_success_and_headers(settings):
    fake = FakeGroq()
    client = make_client(settings, fake)
    parsed, meta = await client.generate_json("system", "user")
    assert parsed["root_cause"]["category"] == "resource_exhaustion"
    assert meta["model"] == "openai/gpt-oss-120b"
    assert meta["usage"]["total_tokens"] == 700
    assert meta["attempts"] == 1
    request = fake.requests[0]
    assert request.headers["user-agent"] == "FixMemoryAI/1.0"
    assert request.headers["authorization"] == "Bearer gsk_test_key_only_for_tests"
    body = fake.last_body
    assert body["response_format"] == {"type": "json_object"}
    assert body["messages"][0]["role"] == "system"
    await client.aclose()


async def test_invalid_json_is_repaired_on_second_call(settings):
    fake = FakeGroq()
    fake.raw_contents = ["not json at all", json.dumps({"ok": True})]
    client = make_client(settings, fake)
    parsed, meta = await client.generate_json("system", "user")
    assert parsed == {"ok": True}
    assert meta["attempts"] == 2
    assert len(fake.requests) == 2
    assert fake.last_body["temperature"] == 0
    await client.aclose()


async def test_invalid_json_twice_raises(settings):
    fake = FakeGroq()
    fake.raw_contents = ["nope", "still nope"]
    client = make_client(settings, fake)
    with pytest.raises(GroqError) as error:
        await client.generate_json("system", "user")
    assert "invalid JSON" in error.value.message
    await client.aclose()


async def test_json_inside_markdown_fence_is_parsed(settings):
    fake = FakeGroq()
    fake.raw_contents = ['```json\n{"value": 3}\n```']
    client = make_client(settings, fake)
    parsed, meta = await client.generate_json("system", "user")
    assert parsed == {"value": 3}
    assert meta["attempts"] == 1
    await client.aclose()


async def test_401_is_not_retried_and_message_is_safe(settings):
    fake = FakeGroq()
    fake.fail_status = 401
    client = make_client(settings, fake)
    with pytest.raises(GroqError) as error:
        await client.generate_json("system", "user")
    assert len(fake.requests) == 1
    assert "API key" in error.value.message
    assert "upstream secret failure detail" not in error.value.message
    assert error.value.status_code == 502
    await client.aclose()


async def test_429_retries_with_backoff_then_raises(settings):
    fake = FakeGroq()
    fake.fail_status = 429
    fake.fail_headers = {"retry-after": "0"}
    client = make_client(settings, fake)
    with pytest.raises(GroqError) as error:
        await client.generate_json("system", "user")
    assert len(fake.requests) == 5  # one try + three rate-limit retries + one normal retry
    assert "rate limit" in error.value.message.lower()
    await client.aclose()


def test_retry_after_header_parsing():
    response = httpx.Response(429, headers={"retry-after": "12"})
    assert GroqClient._retry_after_seconds(response) == 12.75
    response = httpx.Response(429, headers={"x-ratelimit-reset-tokens": "20.7s"})
    assert GroqClient._retry_after_seconds(response) == 21.45
    response = httpx.Response(429, headers={"x-ratelimit-reset-requests": "57m36s"})
    assert GroqClient._retry_after_seconds(response) == 30.0
    assert GroqClient._retry_after_seconds(httpx.Response(429), default=5.0) == 5.0


async def test_missing_key_raises_not_configured(settings):
    no_key = settings.model_copy(update={"groq_api_key": ""})
    fake = FakeGroq()
    client = GroqClient(no_key, transport=httpx.MockTransport(fake.handler))
    with pytest.raises(NotConfiguredError):
        await client.generate_json("system", "user")
    assert fake.requests == []
    await client.aclose()
