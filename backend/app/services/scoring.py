"""Deterministic benchmark scoring. No language model is used for scoring."""

from __future__ import annotations

import re
from typing import Any

from .guardrail import candidate_text


def keyword_hit(text: str, keyword: str) -> bool:
    haystack = (text or "").lower()
    needle = (keyword or "").strip().lower()
    if not haystack or not needle:
        return False
    if " " in needle or "-" in needle or "." in needle or "_" in needle:
        return needle in haystack
    return re.search(rf"\b{re.escape(needle)}", haystack) is not None


def _alternatives(group: Any) -> list[str]:
    if isinstance(group, list):
        return [str(item) for item in group if str(item).strip()]
    if isinstance(group, str) and group.strip():
        return [group]
    return []


def group_score(text: str, groups: Any) -> float | None:
    """Fraction of keyword groups matched. Each group hits when any alias hits."""
    if not isinstance(groups, list) or not groups:
        return None
    hits = 0
    for group in groups:
        aliases = _alternatives(group)
        if any(keyword_hit(text, alias) for alias in aliases):
            hits += 1
    return round(hits / len(groups), 4)


def hits_any_group(text: str, groups: Any) -> bool:
    if not isinstance(groups, list):
        return False
    for group in groups:
        if any(keyword_hit(text, alias) for alias in _alternatives(group)):
            return True
    return False


def score_analysis(analysis: dict[str, Any], ground_truth: dict[str, Any]) -> dict[str, Any]:
    root = analysis.get("root_cause") or {}
    root_text = f"{root.get('summary', '')} {root.get('reasoning', '')}"
    root_cause_match = group_score(root_text, ground_truth.get("root_cause_keyword_groups"))

    recommended = analysis.get("recommended_fix")
    fix_relevance = group_score(candidate_text(recommended), ground_truth.get("fix_keyword_groups"))

    forbidden_groups = ground_truth.get("forbidden_fix_keyword_groups") or []
    forbidden_avoided: bool | None = None
    if forbidden_groups:
        candidates = [recommended] + list(analysis.get("alternative_fixes") or [])
        all_fix_text = " ".join(candidate_text(fix) for fix in candidates if isinstance(fix, dict))
        forbidden_avoided = not hits_any_group(all_fix_text, forbidden_groups)

    evidence = analysis.get("evidence") or []
    evidence_ids = {item.get("id") for item in evidence if item.get("id")}
    cited = list(analysis.get("cited_memory_ids") or [])
    grounded: bool | None = None
    if analysis.get("use_memory"):
        citations_valid = all(citation in evidence_ids for citation in cited)
        grounded = bool(citations_valid and (len(cited) > 0 if evidence_ids else True))

    parts = [value for value in (root_cause_match, fix_relevance) if value is not None]
    quality = round(sum(parts) / len(parts), 4) if parts else None

    timings = analysis.get("timings") or {}
    llm = analysis.get("llm") or {}
    usage = llm.get("usage") or {}

    return {
        "root_cause_match": root_cause_match,
        "fix_relevance": fix_relevance,
        "quality_score": quality,
        "forbidden_fix_avoided": forbidden_avoided,
        "grounded_citations": grounded,
        "guardrail_triggered": bool((analysis.get("guardrail") or {}).get("triggered")),
        "recalled_failed_exact": any(
            item.get("outcome") == "verified_failed" and item.get("compatibility") == "exact" for item in evidence
        ),
        "recalled_success_relevant": any(
            item.get("outcome") == "verified_success" and item.get("compatibility") in ("exact", "compatible")
            for item in evidence
        ),
        "evidence_count": len(evidence),
        "cited_memory_ids": cited,
        "mode": analysis.get("mode"),
        "recommended_fix_title": (recommended or {}).get("title") if isinstance(recommended, dict) else None,
        "root_cause_summary": str(root.get("summary") or ""),
        "latency_ms": int(timings.get("total_ms") or 0),
        "tokens": int(usage.get("total_tokens") or 0),
    }


def _mean(values: list[Any]) -> float | None:
    numbers = [float(value) for value in values if isinstance(value, (int, float))]
    return round(sum(numbers) / len(numbers), 4) if numbers else None


def aggregate_metrics(rows: list[dict[str, Any]], key: str) -> dict[str, Any]:
    scores = [row[key] for row in rows if isinstance(row.get(key), dict)]
    forbidden_cases = [score["forbidden_fix_avoided"] for score in scores if score.get("forbidden_fix_avoided") is not None]
    metrics: dict[str, Any] = {
        "n": len(scores),
        "root_cause_match": _mean([score.get("root_cause_match") for score in scores]),
        "fix_relevance": _mean([score.get("fix_relevance") for score in scores]),
        "quality_score": _mean([score.get("quality_score") for score in scores]),
        "forbidden_fix_avoidance": _mean(forbidden_cases) if forbidden_cases else None,
        "forbidden_fix_cases": len(forbidden_cases),
        "avg_latency_ms": _mean([score.get("latency_ms") for score in scores]),
        "avg_tokens": _mean([score.get("tokens") for score in scores]),
        "guardrail_triggers": sum(1 for score in scores if score.get("guardrail_triggered")),
    }
    if key == "with_hindsight":
        grounded = [score.get("grounded_citations") for score in scores if score.get("grounded_citations") is not None]
        metrics["grounded_citation_rate"] = _mean([1.0 if flag else 0.0 for flag in grounded])
        metrics["memory_hit_rate"] = _mean([1.0 if score.get("recalled_success_relevant") else 0.0 for score in scores])
        metrics["failed_fix_recalled_cases"] = sum(1 for score in scores if score.get("recalled_failed_exact"))
    return metrics


def _delta(first: Any, second: Any) -> float | None:
    if isinstance(first, (int, float)) and isinstance(second, (int, float)):
        return round(float(first) - float(second), 4)
    return None


def build_delta(with_metrics: dict[str, Any], without_metrics: dict[str, Any]) -> dict[str, Any]:
    return {
        "root_cause_match": _delta(with_metrics.get("root_cause_match"), without_metrics.get("root_cause_match")),
        "fix_relevance": _delta(with_metrics.get("fix_relevance"), without_metrics.get("fix_relevance")),
        "quality_score": _delta(with_metrics.get("quality_score"), without_metrics.get("quality_score")),
        "forbidden_fix_avoidance": _delta(
            with_metrics.get("forbidden_fix_avoidance"), without_metrics.get("forbidden_fix_avoidance")
        ),
        "avg_latency_ms": _delta(with_metrics.get("avg_latency_ms"), without_metrics.get("avg_latency_ms")),
    }
