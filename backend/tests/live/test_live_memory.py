"""Live Hindsight contract tests. Run only with: pytest -m live
They need real keys in backend/.env and use the dedicated test bank."""

from __future__ import annotations

import datetime as dt

import pytest

from app.config import Settings
from app.services.hindsight import HindsightClient

pytestmark = pytest.mark.live


def live_settings() -> Settings:
    settings = Settings()
    if not settings.hindsight_configured:
        pytest.skip("HINDSIGHT_API_KEY is not set")
    return settings


def unique_id() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S%f")


async def test_live_retain_then_recall_in_new_client():
    settings = live_settings()
    bank = settings.hindsight_test_bank_id
    stamp = unique_id()
    feedback_id = f"live-{stamp}"
    item = {
        "content": (
            "FixMemory AI live contract test record. Incident: Redis client raised NOAUTH because the "
            "password was missing after a deploy. Verified successful fix: load the REDIS_PASSWORD secret "
            "from the environment and enable TLS with rediss. Service: session-cache. Version: 20.11.0. "
            "Environment: staging. Outcome: VERIFIED_SUCCESS."
        ),
        "context": "verified incident resolution record",
        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
        "document_id": f"fixmemory-live-test-{stamp}",
        "tags": ["fixmemory", "outcome:verified_success", "env:staging"],
        "observation_scopes": "shared",
        "metadata": {
            "source": "fixmemory-live-test",
            "feedback_id": feedback_id,
            "service": "session-cache",
            "version": "20.11.0",
            "environment": "staging",
            "outcome": "verified_success",
            "solution_title": "Load REDIS_PASSWORD from env and enable TLS",
            "solution_summary": "Bind the Redis secret in the deploy config and connect with rediss:// and TLS enabled.",
        },
    }
    writer = HindsightClient(settings)
    response = await writer.retain(bank, [item])
    await writer.aclose()
    assert response["success"] is True
    assert response["items_count"] == 1
    printed = response.get("usage") or {}
    print(f"retain usage: {printed}")

    # New client instance proves the memory persists outside the writer's process state.
    reader = HindsightClient(settings)
    try:
        recall = await reader.recall(
            bank,
            "session-cache Redis NOAUTH error after deploy; how was it fixed in staging?",
            budget="mid",
            max_tokens=2000,
        )
        matches = [r for r in recall["results"] if (r.get("metadata") or {}).get("feedback_id") == feedback_id]
        assert matches, f"retained record was not recalled; got {len(recall['results'])} results"
        match = matches[0]
        assert match["id"]
        assert match["metadata"]["outcome"] == "verified_success"
        print(f"recall match id={match['id']} type={match['type']} score={match['score']}")
    finally:
        await reader.aclose()
    return match["id"]


async def test_live_reflect_returns_structured_output_or_text():
    settings = live_settings()
    bank = settings.hindsight_test_bank_id
    schema = {
        "type": "object",
        "properties": {
            "summary": {"type": "string"},
            "lessons": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["summary", "lessons"],
    }
    client = HindsightClient(settings)
    try:
        result = await client.reflect(
            bank,
            "What lessons were learned about Redis authentication and database connection leaks?",
            response_schema=schema,
            budget="low",
            include_facts=True,
        )
    finally:
        await client.aclose()
    assert result["text"], "reflect returned no text"
    assert isinstance(result["based_on"]["memories"], list)
    if result["structured_output_error"]:
        print(f"structured_output_error: {result['structured_output_error']}")
    print(f"reflect usage={result['usage']} sources={len(result['based_on']['memories'])}")
    assert result["structured_output"] is None or isinstance(result["structured_output"], dict)
