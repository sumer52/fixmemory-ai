"""Loads synthetic history and held-out evaluation datasets."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import Settings

INCIDENT_FIELDS = (
    "title",
    "description",
    "error_logs",
    "service",
    "language",
    "framework",
    "dependency",
    "version",
    "environment",
    "severity",
)


class DatasetService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def directory(self) -> Path:
        return self.settings.data_path

    def _load(self, filename: str) -> list[dict[str, Any]]:
        path = self.directory / filename
        if not path.exists():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        if isinstance(data, dict):
            data = data.get("incidents") or []
        if not isinstance(data, list):
            return []
        return [item for item in data if isinstance(item, dict)]

    def history(self) -> list[dict[str, Any]]:
        return self._load("synthetic_incidents.json")

    def evaluation(self) -> list[dict[str, Any]]:
        return self._load("evaluation_incidents.json")

    @staticmethod
    def to_incident(entry: dict[str, Any]) -> dict[str, Any]:
        incident = {field: entry.get(field, "") for field in INCIDENT_FIELDS}
        incident["title"] = entry.get("title") or "Untitled incident"
        incident["service"] = entry.get("service") or "unknown-service"
        incident["environment"] = entry.get("environment") if entry.get("environment") in (
            "production",
            "staging",
            "development",
            "testing",
            "other",
        ) else "production"
        incident["severity"] = entry.get("severity") if entry.get("severity") in ("critical", "high", "medium", "low") else "high"
        return incident

    @staticmethod
    def _family_counts(items: list[dict[str, Any]]) -> dict[str, int]:
        counts: dict[str, int] = {}
        for item in items:
            family = str(item.get("family") or "unknown")
            counts[family] = counts.get(family, 0) + 1
        return counts

    def summary(self) -> dict[str, Any]:
        history = self.history()
        evaluation = self.evaluation()
        forbidden_cases = sum(
            1 for item in evaluation if (item.get("ground_truth") or {}).get("forbidden_fix_keyword_groups")
        )
        return {
            "history": {
                "count": len(history),
                "families": self._family_counts(history),
                "successes": sum(1 for item in history if item.get("verified_outcome") == "success"),
                "failures": sum(1 for item in history if item.get("verified_outcome") == "failed"),
                "available": bool(history),
            },
            "evaluation": {
                "count": len(evaluation),
                "families": self._family_counts(evaluation),
                "forbidden_fix_cases": forbidden_cases,
                "available": bool(evaluation),
            },
            "data_type": "synthetic",
            "files": ["data/synthetic_incidents.json", "data/evaluation_incidents.json"],
        }

    def samples(self, limit: int = 6) -> list[dict[str, Any]]:
        evaluation = self.evaluation()
        history = [item for item in self.history() if item.get("verified_outcome") == "success"]
        picks: list[tuple[str, dict[str, Any]]] = []
        # Feature evaluation incidents that include a forbidden-fix case first.
        for item in evaluation:
            if (item.get("ground_truth") or {}).get("forbidden_fix_keyword_groups"):
                picks.append(("evaluation", item))
            if len(picks) >= 2:
                break
        for item in evaluation:
            if len(picks) >= 4:
                break
            if all(item.get("id") != picked.get("id") for _, picked in picks):
                picks.append(("evaluation", item))
        for item in history:
            if len(picks) >= limit:
                break
            picks.append(("history", item))
        samples: list[dict[str, Any]] = []
        for source, item in picks[:limit]:
            samples.append(
                {
                    "id": item.get("id"),
                    "label": item.get("title"),
                    "source": source,
                    "family": item.get("family"),
                    "has_forbidden_fix_case": bool((item.get("ground_truth") or {}).get("forbidden_fix_keyword_groups")),
                    "incident": self.to_incident(item),
                }
            )
        return samples
