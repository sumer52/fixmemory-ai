"""Evidence parsing, environment/version compatibility and ranking."""

from __future__ import annotations

import re
from typing import Any

OUTCOME_ALIASES = {
    "verified_success": "verified_success",
    "success": "verified_success",
    "verified_failed": "verified_failed",
    "failed": "verified_failed",
    "partial": "partial",
}
VALID_OUTCOMES = {"verified_success", "verified_failed", "partial", "unverified"}
COMPAT_LABELS = {"exact", "compatible", "unknown", "mismatch"}


def normalize_outcome(value: Any) -> str:
    raw = str(value or "").strip().lower()
    return OUTCOME_ALIASES.get(raw, "unverified")


def parse_major(version: Any) -> int | None:
    match = re.search(r"(\d+)", str(version or ""))
    return int(match.group(1)) if match else None


def compute_compatibility(
    incident_env: Any,
    incident_version: Any,
    memory_env: Any,
    memory_version: Any,
) -> str:
    """Compare incident with memory metadata.

    exact      = same environment and same major version
    compatible = same environment or same major version
    mismatch   = both differ
    unknown    = not enough metadata
    """
    inc_env = str(incident_env or "").strip().lower()
    mem_env = str(memory_env or "").strip().lower()
    inc_major = parse_major(incident_version)
    mem_major = parse_major(memory_version)

    env_known = bool(inc_env and mem_env)
    major_known = inc_major is not None and mem_major is not None
    if not env_known and not major_known:
        return "unknown"

    same_env = env_known and inc_env == mem_env
    same_major = major_known and inc_major == mem_major
    if same_env and same_major:
        return "exact"
    if same_env or same_major:
        return "compatible"
    if env_known and major_known:
        return "mismatch"
    return "unknown"


def relevance_reason(outcome: str, compat: str) -> str:
    if outcome == "verified_failed" and compat == "exact":
        return "Failed before in the same environment and major version. Do not repeat this fix."
    if outcome == "verified_failed":
        return "Failed before in a different environment or major version. Treat it as a caution only."
    if outcome == "verified_success" and compat == "exact":
        return "Worked before in the same environment and major version."
    if outcome == "verified_success" and compat == "compatible":
        return "Worked before in a related environment or major version."
    if outcome == "verified_success":
        return "Worked before, but the environment and major version differ."
    if outcome == "partial":
        return "A developer reported a partial result. Weak evidence."
    return "Outcome was not verified by a developer."


def _rank_key(item: dict[str, Any]) -> int:
    """Order: success exact, success compatible, failed exact, other success,
    partial/unverified, other failed."""
    outcome = item["outcome"]
    compat = item["compatibility"]
    if outcome == "verified_success":
        return {"exact": 0, "compatible": 1}.get(compat, 3)
    if outcome == "verified_failed":
        return {"exact": 2}.get(compat, 5)
    return 4


def build_evidence(results: list[dict[str, Any]], incident: dict[str, Any], max_items: int = 8) -> list[dict[str, Any]]:
    """Turn raw Hindsight recall results into ranked, display-ready evidence."""
    items: list[dict[str, Any]] = []
    for raw in results or []:
        metadata = raw.get("metadata") or {}
        if not isinstance(metadata, dict):
            metadata = {}
        outcome = normalize_outcome(metadata.get("outcome"))
        compat = compute_compatibility(
            incident.get("environment"),
            incident.get("version"),
            metadata.get("environment"),
            metadata.get("version"),
        )
        score = raw.get("score")
        if score is None:
            score = (raw.get("scores") or {}).get("final")
        evidence = {
            "id": str(raw.get("id") or ""),
            "text": str(raw.get("text") or ""),
            "type": str(raw.get("type") or "world"),
            "context": raw.get("context") or "",
            "metadata": {str(k): str(v) for k, v in metadata.items() if v is not None},
            "tags": list(raw.get("tags") or []),
            "mentioned_at": raw.get("mentioned_at"),
            "document_id": raw.get("document_id"),
            "score": round(float(score), 4) if isinstance(score, (int, float)) else None,
            "scores": raw.get("scores") or {},
            "outcome": outcome,
            "compatibility": compat,
            "relevance_reason": relevance_reason(outcome, compat),
            "service": str(metadata.get("service") or ""),
            "memory_version": str(metadata.get("version") or ""),
            "memory_environment": str(metadata.get("environment") or ""),
            "root_cause": str(metadata.get("root_cause") or ""),
            "solution_title": str(metadata.get("solution_title") or ""),
            "solution_summary": str(metadata.get("solution_summary") or ""),
            "solution_steps": str(metadata.get("solution_steps") or ""),
            "failure_notes": str(metadata.get("failure_notes") or ""),
            "lesson": str(metadata.get("lesson") or ""),
        }
        if evidence["id"]:
            items.append(evidence)

    items.sort(key=lambda item: (_rank_key(item), -(item.get("score") or 0.0)))
    # Drop duplicate memory IDs if recall returns the same fact twice.
    unique: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in items:
        if item["id"] in seen:
            continue
        seen.add(item["id"])
        unique.append(item)

    # Selection: applicable verified-failed memories are always kept so the guardrail
    # can see them, even when many success facts rank higher. Then fill the rest by
    # rank, with a per-document cap so one incident's facts cannot crowd out others.
    selected: list[dict[str, Any]] = []
    chosen_ids: set[str] = set()
    doc_counts: dict[str, int] = {}

    def add(item: dict[str, Any], per_doc_cap: int) -> bool:
        if item["id"] in chosen_ids:
            return False
        doc = str(item.get("document_id") or item["id"])
        if doc_counts.get(doc, 0) >= per_doc_cap:
            return False
        selected.append(item)
        chosen_ids.add(item["id"])
        doc_counts[doc] = doc_counts.get(doc, 0) + 1
        return True

    applicable_failed = [
        item
        for item in unique
        if item["outcome"] == "verified_failed" and item["compatibility"] in ("exact", "compatible")
    ]
    for item in applicable_failed[:2]:
        if len(selected) >= max_items:
            break
        add(item, 1)
    for item in unique:
        if len(selected) >= max_items:
            break
        add(item, 2)
    for item in unique:
        if len(selected) >= max_items:
            break
        add(item, max_items)

    selected.sort(key=lambda item: (_rank_key(item), -(item.get("score") or 0.0)))
    return selected[:max_items]


def format_evidence_for_prompt(evidence: list[dict[str, Any]]) -> str:
    if not evidence:
        return "MEMORY EVIDENCE: none. No relevant memory was recalled. Do not cite any memory ID."
    blocks: list[str] = [f"MEMORY EVIDENCE ({len(evidence)} records):"]
    for index, item in enumerate(evidence, start=1):
        lines = [
            f"[MEM {index}] id={item['id']} type={item['type']} outcome={item['outcome']} "
            f"compat={item['compatibility']} env={item['memory_environment'] or 'unknown'} "
            f"version={item['memory_version'] or 'unknown'} service={item['service'] or 'unknown'} "
            f"score={item['score'] if item['score'] is not None else 'n/a'}",
            f"fact: {item['text'][:380]}",
        ]
        if item["solution_title"] or item["solution_summary"]:
            solution = f"{item['solution_title']} — {item['solution_summary']}".strip(" —")
            if item["solution_steps"]:
                solution += f" | steps: {item['solution_steps'][:260]}"
            lines.append(f"recorded_solution: {solution[:420]}")
        if item["outcome"] == "verified_failed" and item["failure_notes"]:
            lines.append(f"failure_notes: {item['failure_notes'][:220]}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
