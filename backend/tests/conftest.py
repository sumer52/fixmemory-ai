"""Shared test fixtures: fake Hindsight and Groq transports, temp SQLite app."""

from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

SAMPLE_INCIDENT = {
    "title": "Payments API timeouts under load",
    "description": "Checkout requests fail with database timeouts after a deploy.",
    "error_logs": (
        "Error: timeout exceeded when trying to connect\n"
        "    at Pool.connect (/app/node_modules/pg-pool/index.js:45:11)\n"
        "    at async query (/app/src/db.js:18:5)\n"
        "connection terminated unexpectedly"
    ),
    "service": "payments-api",
    "language": "JavaScript",
    "framework": "Express",
    "dependency": "pg",
    "version": "18.17.0",
    "environment": "production",
    "severity": "critical",
    "reporter": "qa",
}

DEFAULT_ANALYSIS: dict[str, Any] = {
    "root_cause": {
        "summary": "The database connection pool is exhausted because a client is not released on an error path.",
        "category": "resource_exhaustion",
        "confidence": 0.82,
        "reasoning": "The logs show timeout exceeded when trying to connect from pg-pool.",
    },
    "recommended_fix": {
        "title": "Release the pg client in a finally block",
        "summary": "Wrap the query in try/finally and release the client; set idleTimeoutMillis to 10000.",
        "steps": ["Wrap the query in try/finally", "Call client.release() in finally", "Set idleTimeoutMillis to 10000"],
        "commands": ["npm test"],
        "verification": ["Run the load test and check pool.waitingCount stays at 0"],
    },
    "alternative_fixes": [
        {
            "title": "Add a pool saturation alert",
            "summary": "Alert when waitingCount stays above zero.",
            "steps": ["Export pool metrics", "Create an alert"],
            "when_to_use": "For early detection",
            "memory_id": None,
        }
    ],
    "avoided_solutions": [],
    "cited_memory_ids": [],
    "version_notes": "Applies to pg 8.x on Node 18 and newer.",
}


def success_memory(memory_id: str = "mem-success-1", **overrides: Any) -> dict[str, Any]:
    item: dict[str, Any] = {
        "id": memory_id,
        "text": "The incident was resolved by releasing the database client in a finally block and setting idleTimeoutMillis to 10000.",
        "type": "world",
        "context": "verified incident resolution record",
        "metadata": {
            "source": "fixmemory-ai",
            "outcome": "verified_success",
            "service": "payments-api",
            "environment": "production",
            "version": "18.17.0",
            "root_cause": "A pg client was not released on an error path, so the pool was exhausted.",
            "solution_title": "Release the pg client in a finally block",
            "solution_summary": "Release the client in finally and set idleTimeoutMillis to 10000.",
            "solution_steps": "Wrap the query in try/finally | Call client.release() in finally",
            "failure_notes": "",
        },
        "tags": ["fixmemory", "outcome:verified_success", "env:production"],
        "mentioned_at": "2026-12-01T10:00:00Z",
        "document_id": "fixmemory-history-hist-01",
        "scores": {"final": 0.91, "reranker": 0.8, "semantic": 0.77, "keyword": 1.5},
        "score": None,
    }
    item.update(overrides)
    return item


class FakeHindsight:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.calls = {"put": 0, "retain": 0, "recall": 0, "reflect": 0}
        self.fail_recall = False
        self.fail_retain = False
        self.fail_reflect = False
        self.recall_status = 500
        self.retain_status = 500
        self.remember: list[dict[str, Any]] = []
        self.recall_results: list[dict[str, Any]] = []
        self.reflect_response: dict[str, Any] = {
            "text": "Database pool exhaustion repeats in payments-api. Release clients in a finally block.",
            "structured_output": {
                "summary": "Recurring database pool issues across payments.",
                "recurring_patterns": [
                    {
                        "title": "Postgres pool exhaustion",
                        "description": "Unreleased clients exhaust the pool in payments-api.",
                        "frequency": "3 of 24 history incidents",
                        "affected_services": ["payments-api"],
                        "environments": ["production"],
                        "recommended_action": "Add a lint rule for client.release in finally.",
                    }
                ],
                "lessons": ["Release database clients in finally blocks."],
                "risky_fixes": ["Raising pool max without fixing the leak."],
            },
            "based_on": {"memories": [{"id": "mem-1", "text": "Release client in finally.", "type": "world", "context": ""}]},
            "usage": {"input_tokens": 900, "output_tokens": 120, "total_tokens": 1020},
        }
        self.retain_payloads: list[dict[str, Any]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        body = json.loads(request.content.decode("utf-8")) if request.content else {}

        if request.method == "PUT" and "/banks/" in path:
            self.calls["put"] += 1
            return httpx.Response(200, json={"bank_id": path.rsplit("/", 1)[-1], "name": "bank"})

        if request.method == "POST" and path.endswith("/memories"):
            self.calls["retain"] += 1
            self.retain_payloads.append(body)
            if self.fail_retain:
                return httpx.Response(self.retain_status, json={"detail": "upstream retain explosion"})
            items = body.get("items", [])
            for item in items:
                self.remember.append(item)
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "bank_id": path.split("/")[-3],
                    "items_count": len(items),
                    "async": False,
                    "operation_id": None,
                    "usage": {"input_tokens": 120, "output_tokens": 30, "total_tokens": 150},
                },
            )

        if request.method == "POST" and path.endswith("/memories/recall"):
            self.calls["recall"] += 1
            if self.fail_recall:
                return httpx.Response(self.recall_status, json={"detail": "upstream recall explosion"})
            return httpx.Response(200, json={"results": copy.deepcopy(self.recall_results)})

        if request.method == "POST" and path.endswith("/reflect"):
            self.calls["reflect"] += 1
            if self.fail_reflect:
                return httpx.Response(503, json={"detail": "upstream reflect explosion"})
            return httpx.Response(200, json=copy.deepcopy(self.reflect_response))

        return httpx.Response(404, json={"detail": f"unexpected path {path}"})

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)


class FakeGroq:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.last_body: dict[str, Any] = {}
        self.outputs: list[str] = []
        self.raw_contents: list[str] = []
        self.fail_status: int | None = None
        self.fail_headers: dict[str, str] = {}
        self.usage = {"prompt_tokens": 500, "completion_tokens": 200, "total_tokens": 700}

    def queue(self, output: dict[str, Any] | str) -> None:
        self.outputs.append(output if isinstance(output, str) else json.dumps(output))

    def _default_content(self, body: dict[str, Any]) -> str:
        output = copy.deepcopy(DEFAULT_ANALYSIS)
        user_prompt = ""
        for message in body.get("messages", []):
            if message.get("role") == "user":
                user_prompt += str(message.get("content") or "")
        if "MEMORY EVIDENCE (" in user_prompt:
            ids = re.findall(r"id=([A-Za-z0-9\-_]+)", user_prompt)
            output["cited_memory_ids"] = ids[:1]
        return json.dumps(output)

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        body = json.loads(request.content.decode("utf-8")) if request.content else {}
        self.last_body = body
        if self.fail_status is not None:
            return httpx.Response(
                self.fail_status,
                json={"error": {"message": "upstream secret failure detail"}},
                headers=self.fail_headers,
            )
        if self.raw_contents:
            content = self.raw_contents.pop(0)
        elif self.outputs:
            content = self.outputs.pop(0)
        else:
            content = self._default_content(body)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": content}}], "usage": dict(self.usage)},
        )

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        hindsight_api_key="hsk_test_key_only_for_tests",
        hindsight_bank_id="test-bank",
        hindsight_bench_bank_id="test-bank-bench",
        hindsight_base_url="https://hindsight.test",
        groq_api_key="gsk_test_key_only_for_tests",
        groq_base_url="https://groq.test/openai/v1",
        supabase_url="",
        supabase_service_key="",
        storage_backend="sqlite",
        sqlite_path=str(tmp_path / "test.db"),
        data_dir=str(tmp_path / "data"),
        rate_limit_per_minute=0,
        hindsight_timeout_seconds=2,
        groq_timeout_seconds=2,
        max_evidence=8,
    )


@pytest.fixture
def fake_hindsight() -> FakeHindsight:
    return FakeHindsight()


@pytest.fixture
def fake_groq() -> FakeGroq:
    return FakeGroq()


@pytest.fixture
def app(settings: Settings, fake_hindsight: FakeHindsight, fake_groq: FakeGroq):
    return create_app(settings, hindsight_transport=fake_hindsight.transport, groq_transport=fake_groq.transport)


@pytest.fixture
def client(app):
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def analyze_payload() -> dict[str, Any]:
    return {"incident": copy.deepcopy(SAMPLE_INCIDENT), "use_memory": True}
