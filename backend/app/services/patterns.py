"""Recurring pattern discovery with Hindsight Reflect."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from ..config import Settings
from ..errors import NotConfiguredError
from ..storage import now_iso
from .hindsight import NOT_CONFIGURED, HindsightClient

REFLECT_QUERY = (
    "Analyse the stored FixMemory incident learnings. Identify recurring root-cause patterns across "
    "services, environments and software versions. Identify fixes that were verified successful, "
    "fixes that were verified to fail and in which environment and version, and version or "
    "environment differences. Give concrete preventive actions for engineering teams."
)

REFLECT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "recurring_patterns": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "frequency": {"type": "string"},
                    "affected_services": {"type": "array", "items": {"type": "string"}},
                    "environments": {"type": "array", "items": {"type": "string"}},
                    "recommended_action": {"type": "string"},
                },
                "required": ["title", "description", "recommended_action"],
            },
        },
        "lessons": {"type": "array", "items": {"type": "string"}},
        "risky_fixes": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["summary", "recurring_patterns", "lessons"],
}


def _text(value: Any, limit: int = 2000) -> str:
    return value.strip()[:limit] if isinstance(value, str) else ""


def _text_list(value: Any, limit: int = 12) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        if isinstance(item, (str, int, float)) and str(item).strip():
            out.append(str(item).strip()[:600])
        if len(out) >= limit:
            break
    return out


def _normalize_patterns(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    patterns: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        title = _text(item.get("title"), 200)
        description = _text(item.get("description"), 1500)
        if not (title or description):
            continue
        patterns.append(
            {
                "title": title or description[:80],
                "description": description,
                "frequency": _text(item.get("frequency"), 100),
                "affected_services": _text_list(item.get("affected_services"), 10),
                "environments": _text_list(item.get("environments"), 10),
                "recommended_action": _text(item.get("recommended_action"), 800),
            }
        )
        if len(patterns) >= 12:
            break
    return patterns


class PatternService:
    def __init__(self, settings: Settings, hindsight: HindsightClient, storage: Any) -> None:
        self.settings = settings
        self.hindsight = hindsight
        self.storage = storage

    async def reflect(self, focus: str = "") -> dict[str, Any]:
        if not self.hindsight.configured:
            raise NotConfiguredError(f"{NOT_CONFIGURED} Patterns need Hindsight Reflect.")
        clean_focus = (focus or "").strip()[:500]
        query = REFLECT_QUERY + (f" Focus for this report: {clean_focus}" if clean_focus else "")
        result = await self.hindsight.reflect(
            self.settings.hindsight_bank_id,
            query,
            response_schema=REFLECT_SCHEMA,
            budget=self.settings.hindsight_reflect_budget,
            include_facts=True,
            max_tokens=2048,
        )

        structured = result.get("structured_output") or {}
        warnings: list[str] = []
        if not structured:
            warnings.append("Hindsight returned no structured output. The text below is the raw reflection.")
            if result.get("structured_output_error"):
                warnings.append(f"Structured output error: {str(result['structured_output_error'])[:300]}")
        elif result.get("structured_output_error"):
            warnings.append(f"Structured output error: {str(result['structured_output_error'])[:300]}")

        report: dict[str, Any] = {
            "id": str(uuid4()),
            "created_at": now_iso(),
            "focus": clean_focus,
            "bank_id": self.settings.hindsight_bank_id,
            "summary": _text(structured.get("summary"), 2500),
            "recurring_patterns": _normalize_patterns(structured.get("recurring_patterns")),
            "lessons": _text_list(structured.get("lessons")),
            "risky_fixes": _text_list(structured.get("risky_fixes")),
            "text": result.get("text") or "",
            "sources": result.get("based_on", {}).get("memories", []),
            "usage": result.get("usage") or {},
            "latency_ms": result.get("latency_ms") or 0,
            "structured_output_available": bool(structured),
            "structured_output_error": result.get("structured_output_error"),
            "warnings": warnings,
        }
        await self.storage.save_pattern_report(report)
        return report
