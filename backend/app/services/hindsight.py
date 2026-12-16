"""Hindsight Cloud memory client: bank setup, Retain, Recall, Reflect.

API shapes verified against https://docs.hindsight.vectorize.io and
https://api.hindsight.vectorize.io/openapi.json on 2026-12-16.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any
from urllib.parse import quote

import httpx

from ..config import Settings
from ..errors import HindsightError, NotConfiguredError

BANK_MISSION = (
    "FixMemory AI incident response memory. It stores verified incident root causes, "
    "verified successful fixes and verified failed fixes with software versions and environments."
)
BANK_BACKGROUND = (
    "Records are written by FixMemory AI only after a human developer verifies the outcome "
    "of a fix. Use verified_failed records to warn against repeating fixes that did not work "
    "in the same environment and major version."
)
RETAIN_MISSION = (
    "Extract the incident, the service and stack, the version and environment, the verified "
    "root cause, the applied solution, the verified outcome (success or failure) and the lesson. "
    "Keep failed fixes clearly separate from successful fixes."
)
NOT_CONFIGURED = "Hindsight is not configured on the server (missing HINDSIGHT_API_KEY)."


def _to_float(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


class HindsightClient:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.settings = settings
        self._transport = transport
        self._http: httpx.AsyncClient | None = None
        self._ensured: set[str] = set()

    @property
    def configured(self) -> bool:
        return self.settings.hindsight_configured

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.settings.hindsight_api_key.strip()}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": self.settings.user_agent,
        }

    def _client(self) -> httpx.AsyncClient:
        if self._http is None:
            self._http = httpx.AsyncClient(
                base_url=self.settings.hindsight_base_url.rstrip("/"),
                headers=self._headers(),
                timeout=httpx.Timeout(self.settings.hindsight_timeout_seconds),
                transport=self._transport,
            )
        return self._http

    async def aclose(self) -> None:
        if self._http is not None:
            await self._http.aclose()
            self._http = None

    @staticmethod
    def _error_message(status: int, body: Any) -> str:
        if status == 401:
            return "Hindsight rejected the API key (HTTP 401). Check HINDSIGHT_API_KEY."
        if status == 402:
            return "Hindsight has insufficient credits (HTTP 402). Add credits to the Hindsight account."
        if status == 404:
            return "Hindsight bank was not found (HTTP 404)."
        if status == 409:
            return "Hindsight reported an operation conflict (HTTP 409)."
        if status == 429:
            return "Hindsight rate limit was reached (HTTP 429). Try again shortly."
        # Upstream error bodies are never included in user-facing messages.
        return f"Hindsight request failed (HTTP {status}). Try again shortly."

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        retries: int = 2,
    ) -> dict[str, Any]:
        if not self.configured:
            raise NotConfiguredError(NOT_CONFIGURED)
        client = self._client()
        last_error: HindsightError | None = None
        for attempt in range(retries + 1):
            try:
                response = await client.request(method, path, json=json)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = HindsightError(
                    "Hindsight did not respond in time. Memory is unavailable for this request.",
                    status_code=502,
                )
                if attempt < retries:
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
                raise last_error from exc

            if response.status_code == 429 or response.status_code >= 500:
                try:
                    body = response.json()
                except ValueError:
                    body = None
                last_error = HindsightError(
                    self._error_message(response.status_code, body),
                    status_code=502,
                    upstream_status=response.status_code,
                )
                if attempt < retries:
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
                raise last_error

            if response.status_code >= 400:
                try:
                    body = response.json()
                except ValueError:
                    body = None
                raise HindsightError(
                    self._error_message(response.status_code, body),
                    status_code=502,
                    upstream_status=response.status_code,
                )

            try:
                data = response.json()
            except ValueError as exc:
                raise HindsightError("Hindsight returned an invalid response.", status_code=502) from exc
            if not isinstance(data, dict):
                raise HindsightError("Hindsight returned an unexpected response.", status_code=502)
            return data

        raise last_error or HindsightError("Hindsight request failed.", status_code=502)

    async def ensure_bank(self, bank_id: str) -> None:
        """Create or update the bank once per process. PUT is idempotent."""
        if not self.configured:
            raise NotConfiguredError(NOT_CONFIGURED)
        if bank_id in self._ensured:
            return
        path = f"/v1/default/banks/{quote(bank_id, safe='')}"
        await self._request(
            "PUT",
            path,
            json={
                "name": bank_id,
                "mission": BANK_MISSION,
                "background": BANK_BACKGROUND,
                "retain_mission": RETAIN_MISSION,
            },
        )
        self._ensured.add(bank_id)

    async def delete_bank(self, bank_id: str) -> None:
        """Delete a bank. Used by the integration test to clean up temporary banks."""
        if not self.configured:
            raise NotConfiguredError(NOT_CONFIGURED)
        await self._request("DELETE", f"/v1/default/banks/{quote(bank_id, safe='')}")
        self._ensured.discard(bank_id)

    async def retain(self, bank_id: str, items: list[dict[str, Any]], async_: bool = False) -> dict[str, Any]:
        """Store memory items. Synchronous by default so recall sees them at once.

        With async_=True Hindsight returns an operation_id. Use wait_for_operation()
        to wait for processing, because memory is not recallable until it completes.
        """
        if not items:
            raise HindsightError("No memory items were given to retain.", status_code=400)
        await self.ensure_bank(bank_id)
        data = await self._request(
            "POST",
            f"/v1/default/banks/{quote(bank_id, safe='')}/memories",
            json={"items": items, "async": bool(async_)},
        )
        return {
            "success": bool(data.get("success", False)),
            "bank_id": str(data.get("bank_id") or bank_id),
            "items_count": int(data.get("items_count") or len(items)),
            "async": bool(data.get("async", async_)),
            "operation_id": data.get("operation_id"),
            "usage": data.get("usage") or {},
        }

    @staticmethod
    def _normalize_recall_item(raw: dict[str, Any]) -> dict[str, Any]:
        metadata_raw = raw.get("metadata") or {}
        metadata: dict[str, str] = {}
        if isinstance(metadata_raw, dict):
            for key, value in metadata_raw.items():
                if value is not None:
                    metadata[str(key)] = str(value)
        scores_raw = raw.get("scores") or {}
        scores = {
            "final": _to_float(scores_raw.get("final")) if isinstance(scores_raw, dict) else None,
            "reranker": _to_float(scores_raw.get("reranker")) if isinstance(scores_raw, dict) else None,
            "semantic": _to_float(scores_raw.get("semantic")) if isinstance(scores_raw, dict) else None,
            "keyword": _to_float(scores_raw.get("keyword")) if isinstance(scores_raw, dict) else None,
        }
        tags = raw.get("tags") or []
        return {
            "id": str(raw.get("id") or ""),
            "text": str(raw.get("text") or ""),
            "type": str(raw.get("type") or "world"),
            "context": raw.get("context") or "",
            "metadata": metadata,
            "tags": [str(t) for t in tags] if isinstance(tags, list) else [],
            "mentioned_at": raw.get("mentioned_at"),
            "document_id": raw.get("document_id"),
            "chunk_id": raw.get("chunk_id"),
            "scores": scores,
            "score": scores["final"],
        }

    async def recall(
        self,
        bank_id: str,
        query: str,
        *,
        budget: str | None = None,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        """Recall relevant memory facts. No tag filter so every environment is visible."""
        clean_query = (query or "").strip()
        if not clean_query:
            raise HindsightError("Recall query is empty.", status_code=400)
        await self.ensure_bank(bank_id)
        started = time.perf_counter()
        data = await self._request(
            "POST",
            f"/v1/default/banks/{quote(bank_id, safe='')}/memories/recall",
            json={
                "query": clean_query[:4000],
                "budget": budget or self.settings.hindsight_recall_budget,
                "max_tokens": int(max_tokens or self.settings.recall_max_tokens),
            },
        )
        raw_results = data.get("results") or []
        results = [self._normalize_recall_item(item) for item in raw_results if isinstance(item, dict)]
        return {
            "results": results,
            "count": len(results),
            "latency_ms": int((time.perf_counter() - started) * 1000),
        }

    async def reflect(
        self,
        bank_id: str,
        query: str,
        *,
        response_schema: dict[str, Any] | None = None,
        budget: str | None = None,
        include_facts: bool = True,
        max_tokens: int = 2048,
    ) -> dict[str, Any]:
        """Ask Hindsight to reason over stored memories. `include.facts` must be an object."""
        clean_query = (query or "").strip()
        if not clean_query:
            raise HindsightError("Reflect query is empty.", status_code=400)
        await self.ensure_bank(bank_id)
        body: dict[str, Any] = {
            "query": clean_query,
            "budget": budget or self.settings.hindsight_reflect_budget,
            "max_tokens": int(max_tokens),
        }
        if include_facts:
            body["include"] = {"facts": {}}
        if response_schema:
            body["response_schema"] = response_schema
        started = time.perf_counter()
        data = await self._request(
            "POST",
            f"/v1/default/banks/{quote(bank_id, safe='')}/reflect",
            json=body,
        )
        based_on_raw = data.get("based_on") or {}
        memories: list[dict[str, Any]] = []
        if isinstance(based_on_raw, dict):
            for item in based_on_raw.get("memories") or []:
                if isinstance(item, dict):
                    memories.append(
                        {
                            "id": str(item.get("id") or ""),
                            "text": str(item.get("text") or ""),
                            "type": str(item.get("type") or ""),
                            "context": item.get("context") or "",
                        }
                    )
        structured = data.get("structured_output")
        return {
            "text": str(data.get("text") or ""),
            "structured_output": structured if isinstance(structured, dict) else None,
            "structured_output_error": data.get("structured_output_error"),
            "based_on": {"memories": memories},
            "usage": data.get("usage") or {},
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "bank_id": bank_id,
        }

    async def get_operation(self, bank_id: str, operation_id: str) -> dict[str, Any]:
        """Read one async operation: pending, processing, completed, failed, cancelled or not_found."""
        clean_id = (operation_id or "").strip()
        if not clean_id:
            raise HindsightError("Hindsight operation ID is empty.", status_code=400)
        data = await self._request(
            "GET",
            f"/v1/default/banks/{quote(bank_id, safe='')}/operations/{quote(clean_id, safe='')}",
        )
        return {
            "operation_id": str(data.get("operation_id") or clean_id),
            "status": str(data.get("status") or "unknown"),
            "operation_type": data.get("operation_type"),
            "error_message": data.get("error_message"),
            "created_at": data.get("created_at"),
            "completed_at": data.get("completed_at"),
        }

    async def wait_for_operation(
        self,
        bank_id: str,
        operation_id: str,
        *,
        timeout: float = 180.0,
        initial_interval: float = 1.0,
        max_interval: float = 5.0,
    ) -> dict[str, Any]:
        """Poll an async Retain operation until it completes.

        Memory processing delays are normal. Poll with backoff up to `timeout` seconds.
        Raises HindsightError with a safe message on failure, cancellation or timeout.
        """
        started = time.monotonic()
        deadline = started + max(0.1, float(timeout))
        interval = max(0.1, float(initial_interval))
        polls = 0
        last_status = "unknown"
        while True:
            polls += 1
            try:
                operation = await self.get_operation(bank_id, operation_id)
            except HindsightError as exc:
                # A timeout or transient upstream error is worth one more poll until the deadline.
                if time.monotonic() >= deadline:
                    raise
                operation = {"status": "unknown", "operation_id": operation_id, "error_message": None}
                last_status = f"poll_error:{exc.upstream_status or exc.status_code}"
            status = operation.get("status") or "unknown"
            if status not in {"unknown"}:
                last_status = status
            if status == "completed":
                return {
                    **operation,
                    "polls": polls,
                    "waited_ms": int((time.monotonic() - started) * 1000),
                }
            if status in {"failed", "cancelled", "not_found"}:
                raise HindsightError(
                    f"Hindsight memory processing {status} (operation {operation_id}). Check the operation and retry.",
                    status_code=502,
                    upstream_status=409 if status == "failed" else 404,
                )
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise HindsightError(
                    f"Hindsight memory processing did not finish in {int(timeout)}s "
                    f"(operation {operation_id}, last status {last_status}). Try again shortly.",
                    status_code=504,
                )
            await asyncio.sleep(min(interval, remaining))
            interval = min(interval * 1.5, max(0.1, float(max_interval)))

    async def wait_for_recall(
        self,
        bank_id: str,
        query: str,
        *,
        match: Any = None,
        timeout: float = 60.0,
        initial_interval: float = 1.0,
        max_interval: float = 5.0,
        budget: str | None = None,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        """Poll Recall until a predicate matches, to absorb memory processing delays.

        `match` is a callable that takes the list of recalled results and returns True when
        the expected memory is visible. If no match happens before `timeout`, the last
        recall result is returned with ready=False so the caller can degrade safely.
        """
        started = time.monotonic()
        deadline = started + max(0.1, float(timeout))
        interval = max(0.1, float(initial_interval))
        attempts = 0
        while True:
            attempts += 1
            result = await self.recall(bank_id, query, budget=budget, max_tokens=max_tokens)
            matched = True if match is None else bool(match(result["results"]))
            ready = matched or time.monotonic() >= deadline
            if matched or ready:
                result.update(
                    {
                        "ready": matched,
                        "attempts": attempts,
                        "waited_ms": int((time.monotonic() - started) * 1000),
                    }
                )
                return result
            await asyncio.sleep(min(interval, max(0.0, deadline - time.monotonic())))
            interval = min(interval * 1.5, max(0.1, float(max_interval)))
