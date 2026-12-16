"""Live Groq contract test. Run only with: pytest -m live"""

from __future__ import annotations

import httpx
import pytest

from app.config import Settings
from app.services.llm import GroqClient

pytestmark = pytest.mark.live


async def test_live_groq_model_exists_and_returns_json():
    settings = Settings()
    if not settings.groq_configured:
        pytest.skip("GROQ_API_KEY is not set")
    async with httpx.AsyncClient(
        base_url=settings.groq_base_url.rstrip("/"),
        headers={"Authorization": f"Bearer {settings.groq_api_key}", "User-Agent": settings.user_agent},
        timeout=30,
    ) as http:
        models = await http.get("/models")
    assert models.status_code == 200, models.text[:200]
    ids = [item.get("id") for item in models.json().get("data", [])]
    assert settings.groq_model in ids, f"{settings.groq_model} not in {ids}"

    client = GroqClient(settings)
    try:
        parsed, meta = await client.generate_json(
            "Return only a JSON object with keys ok (boolean) and service (string).",
            "Set ok=true and service='fixmemory-ai'.",
            max_tokens=200,
        )
    finally:
        await client.aclose()
    assert parsed.get("ok") is True
    assert parsed.get("service") == "fixmemory-ai"
    assert meta["usage"]["total_tokens"] > 0
    print(f"model={meta['model']} latency_ms={meta['latency_ms']} usage={meta['usage']}")
