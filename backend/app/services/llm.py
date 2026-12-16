"""Groq chat client with JSON mode, one repair attempt and safe errors."""

from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Any

import httpx

from ..config import Settings
from ..errors import GroqError, NotConfiguredError

NOT_CONFIGURED = "Groq is not configured on the server (missing GROQ_API_KEY)."


class GroqClient:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.settings = settings
        self._transport = transport
        self._http: httpx.AsyncClient | None = None

    @property
    def configured(self) -> bool:
        return self.settings.groq_configured

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.settings.groq_api_key.strip()}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            # Groq's edge blocks the default Python user agent (Cloudflare 1010).
            "User-Agent": self.settings.user_agent,
        }

    def _client(self) -> httpx.AsyncClient:
        if self._http is None:
            self._http = httpx.AsyncClient(
                base_url=self.settings.groq_base_url.rstrip("/"),
                headers=self._headers(),
                timeout=httpx.Timeout(self.settings.groq_timeout_seconds),
                transport=self._transport,
            )
        return self._http

    async def aclose(self) -> None:
        if self._http is not None:
            await self._http.aclose()
            self._http = None

    @staticmethod
    def _safe_error(status: int) -> str:
        if status in (401, 403):
            return f"Groq rejected the API key (HTTP {status}). Check GROQ_API_KEY."
        if status == 404:
            return "Groq model was not found (HTTP 404). Check GROQ_MODEL."
        if status == 429:
            return "Groq rate limit was reached (HTTP 429). Try again shortly."
        if status in (400, 413, 422):
            return f"Groq rejected the request (HTTP {status})."
        return f"Groq is unavailable right now (HTTP {status})."

    @staticmethod
    def _upstream_code(response: httpx.Response) -> str | None:
        """Return only the upstream error type/code for diagnostics. Never the message text."""
        try:
            error = response.json().get("error") or {}
        except (ValueError, AttributeError):
            return None
        if not isinstance(error, dict):
            return None
        kind = str(error.get("type") or "")[:60]
        code = str(error.get("code") or "")[:60]
        joined = "/".join(part for part in (kind, code) if part)
        return joined or None

    @staticmethod
    def _retry_after_seconds(response: httpx.Response, default: float = 5.0) -> float:
        """Read Groq's rate limit reset hints. Waits are capped at 30 seconds."""
        for header in ("retry-after", "x-ratelimit-reset-tokens", "x-ratelimit-reset-requests"):
            raw = response.headers.get(header)
            if not raw:
                continue
            match = re.match(r"\s*([0-9]+(?:\.[0-9]+)?)\s*(ms|s|m)?", raw)
            if not match:
                continue
            value = float(match.group(1))
            unit = match.group(2) or "s"
            if unit == "ms":
                value /= 1000.0
            elif unit == "m":
                value *= 60.0
            return max(0.5, min(value + 0.75, 30.0))
        return default

    async def _chat(
        self,
        payload: dict[str, Any],
        retries: int = 1,
        rate_limit_retries: int = 3,
    ) -> tuple[str, dict[str, Any]]:
        if not self.configured:
            raise NotConfiguredError(NOT_CONFIGURED)
        client = self._client()
        attempt = 0
        rate_attempt = 0
        while True:
            started = time.perf_counter()
            try:
                response = await client.post("/chat/completions", json=payload)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt < retries:
                    attempt += 1
                    await asyncio.sleep(0.8)
                    continue
                raise GroqError("Groq did not respond in time. Try again shortly.", status_code=504) from exc
            elapsed = int((time.perf_counter() - started) * 1000)

            if response.status_code == 429 and rate_attempt < rate_limit_retries:
                wait = self._retry_after_seconds(response, default=5.0 * (rate_attempt + 1))
                rate_attempt += 1
                await asyncio.sleep(wait)
                continue
            if response.status_code == 429 or response.status_code >= 500:
                if attempt < retries:
                    attempt += 1
                    await asyncio.sleep(1.0 * attempt)
                    continue
            if response.status_code >= 400:
                raise GroqError(
                    self._safe_error(response.status_code),
                    status_code=502,
                    upstream_status=response.status_code,
                    upstream_code=self._upstream_code(response),
                )
            try:
                data = response.json()
                content = data["choices"][0]["message"]["content"] or ""
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise GroqError("Groq returned an unexpected response.", status_code=502) from exc
            usage = data.get("usage") or {}
            return str(content), {
                "latency_ms": elapsed,
                "usage": {
                    "input_tokens": int(usage.get("prompt_tokens") or 0),
                    "output_tokens": int(usage.get("completion_tokens") or 0),
                    "total_tokens": int(usage.get("total_tokens") or 0),
                },
            }

    @staticmethod
    def _parse_json(content: str) -> dict[str, Any] | None:
        text = (content or "").strip()
        if not text:
            return None
        candidates = [text]
        fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
        if fenced:
            candidates.append(fenced.group(1).strip())
        first, last = text.find("{"), text.rfind("}")
        if first != -1 and last > first:
            candidates.append(text[first : last + 1])
        for candidate in candidates:
            try:
                parsed = json.loads(candidate)
            except (json.JSONDecodeError, TypeError):
                continue
            if isinstance(parsed, dict):
                return parsed
        return None

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.1,
        max_tokens: int = 3500,
        model: str | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Return (parsed_json_object, meta). One repair call on invalid JSON."""
        chosen_model = model or self.settings.groq_model
        payload = {
            "model": chosen_model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        content, meta = await self._chat(payload)
        parsed = self._parse_json(content)
        attempts = 1
        total_latency = meta["latency_ms"]
        total_usage = dict(meta["usage"])

        if parsed is None:
            repair_payload = {
                "model": chosen_model,
                "temperature": 0,
                "max_tokens": max_tokens,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": "You repair malformed JSON. Return only one valid JSON object. No markdown."},
                    {
                        "role": "user",
                        "content": "Return this content as one valid JSON object with the same data:\n" + content[:6000],
                    },
                ],
            }
            repaired_content, repair_meta = await self._chat(repair_payload, retries=0)
            attempts = 2
            total_latency += repair_meta["latency_ms"]
            for key in ("input_tokens", "output_tokens", "total_tokens"):
                total_usage[key] = int(total_usage.get(key, 0)) + int(repair_meta["usage"].get(key, 0))
            parsed = self._parse_json(repaired_content)
            if parsed is None:
                raise GroqError("The model returned invalid JSON twice. Try again.", status_code=502)

        return parsed, {"model": chosen_model, "latency_ms": total_latency, "usage": total_usage, "attempts": attempts}
