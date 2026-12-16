"""Deterministic guardrail against repeating verified-failed fixes.

The model is instructed not to repeat a failed fix. This module checks the
output anyway. A candidate fix is blocked only when a verified_failed memory
has compat=exact (same environment and same major version) and the candidate
shares most of the failed solution's meaningful words.
"""

from __future__ import annotations

import re
from typing import Any

BLOCK_CONTAINMENT = 0.55
MIN_SHARED_TOKENS = 4

STOPWORDS = {
    "the", "a", "an", "and", "or", "for", "to", "of", "in", "on", "with", "by", "from", "at", "as",
    "is", "are", "was", "were", "be", "been", "being", "it", "its", "this", "that", "these", "those",
    "then", "than", "into", "after", "before", "when", "if", "not", "no", "yes", "do", "does", "did",
    "you", "your", "we", "our", "us", "they", "them", "their", "there", "here", "what", "which", "who",
    "how", "why", "where", "while", "about", "over", "under", "again", "once", "up", "down", "out", "off",
    "use", "using", "used", "set", "add", "check", "run", "should", "must", "can", "could", "will",
    "would", "may", "might", "all", "any", "each", "per", "via", "new", "old", "also", "only", "just",
    "more", "most", "less", "least", "very", "have", "has", "had", "make", "made", "ensure", "need",
    "service", "server", "application", "app", "instance", "issue", "problem", "error", "fix", "change",
    "update", "file", "code", "config", "configuration", "environment", "value", "values", "option",
    "options", "step", "steps", "following", "then", "first", "next", "finally", "try", "verify",
    "restart", "restarted", "restarting", "deploy", "redeploy", "apply", "applied", "simple", "quick",
}


def meaningful_tokens(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9][a-z0-9_.\-]*", (text or "").lower())
    result: set[str] = set()
    for token in tokens:
        token = token.strip(".-_")
        if len(token) < 3 or token in STOPWORDS:
            continue
        result.add(token)
    return result


def candidate_text(fix: dict[str, Any] | None) -> str:
    if not isinstance(fix, dict):
        return ""
    parts: list[str] = []
    for key in ("title", "summary"):
        value = fix.get(key)
        if isinstance(value, str):
            parts.append(value)
    for key in ("steps", "commands"):
        value = fix.get(key)
        if isinstance(value, list):
            parts.extend(str(item) for item in value)
    return " ".join(parts)


def failed_solution_text(memory: dict[str, Any]) -> str:
    parts = [memory.get("solution_title") or "", memory.get("solution_summary") or ""]
    if memory.get("solution_steps"):
        parts.append(str(memory["solution_steps"]).replace("|", " "))
    if not any(p.strip() for p in parts):
        parts.append(memory.get("text") or "")
    return " ".join(str(p) for p in parts)


def find_blocking_memory(
    fix: dict[str, Any] | None,
    failed_memories: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[str], float] | None:
    cand_tokens = meaningful_tokens(candidate_text(fix))
    if len(cand_tokens) < MIN_SHARED_TOKENS:
        return None
    for memory in failed_memories:
        fail_tokens = meaningful_tokens(failed_solution_text(memory))
        if len(fail_tokens) < MIN_SHARED_TOKENS:
            continue
        shared = cand_tokens & fail_tokens
        containment = len(shared) / min(len(cand_tokens), len(fail_tokens))
        if len(shared) >= MIN_SHARED_TOKENS and containment >= BLOCK_CONTAINMENT:
            return memory, sorted(shared), containment
    return None


def _avoided_entry(memory: dict[str, Any], shared: list[str]) -> dict[str, Any]:
    return {
        "memory_id": memory["id"],
        "solution": memory.get("solution_title") or (memory.get("solution_summary") or memory.get("text", ""))[:160],
        "reason": (
            "Blocked by guardrail: matches a fix that failed in the same environment "
            f"({memory.get('memory_environment') or 'unknown'}) and major version "
            f"({memory.get('memory_version') or 'unknown'}). Shared terms: {', '.join(shared[:8])}."
        ),
    }


def apply_guardrail(
    parsed: dict[str, Any],
    evidence: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return (updated_parsed, guardrail_report).

    Mutates a shallow copy of parsed. Rules:
      - verified_failed + compat=exact blocks a candidate fix.
      - A blocked recommended fix is moved to avoided_solutions and the first
        non-blocked alternative is promoted.
      - If no alternative remains, recommended_fix becomes None and withheld=True.
    """
    result = dict(parsed)
    avoided = [dict(item) for item in (result.get("avoided_solutions") or [])]
    failed_exact = [
        item for item in evidence if item.get("outcome") == "verified_failed" and item.get("compatibility") == "exact"
    ]
    blocked: list[dict[str, Any]] = []

    if not failed_exact:
        result["avoided_solutions"] = avoided
        return result, {
            "triggered": False,
            "blocked": [],
            "withheld": False,
            "notes": "No verified-failed memory applies to this environment and major version.",
        }

    def block(fix: dict[str, Any] | None, source: str) -> bool:
        if not isinstance(fix, dict):
            return False
        hit = find_blocking_memory(fix, failed_exact)
        if not hit:
            return False
        memory, shared, containment = hit
        entry = _avoided_entry(memory, shared)
        entry["blocked_source"] = source
        entry["containment"] = round(containment, 3)
        blocked.append(entry)
        if not any(a.get("memory_id") == entry["memory_id"] and a.get("solution") == entry["solution"] for a in avoided):
            avoided.append({k: entry[k] for k in ("memory_id", "solution", "reason")})
        return True

    recommended = result.get("recommended_fix")
    recommended_blocked = block(recommended, "recommended_fix")

    alternatives_in = [alt for alt in (result.get("alternative_fixes") or []) if isinstance(alt, dict)]
    kept_alternatives: list[dict[str, Any]] = []
    for alt in alternatives_in:
        if block(alt, "alternative_fix"):
            continue
        kept_alternatives.append(alt)

    withheld = False
    if recommended_blocked:
        if kept_alternatives:
            recommended = kept_alternatives.pop(0)
            recommended["promoted_by_guardrail"] = True
        else:
            recommended = None
            withheld = True

    result["recommended_fix"] = recommended
    result["alternative_fixes"] = kept_alternatives
    result["avoided_solutions"] = avoided

    if blocked:
        notes = (
            f"Guardrail blocked {len(blocked)} candidate fix(es) that repeated verified-failed fixes "
            "from the same environment and major version."
        )
        if withheld:
            notes += " No safe alternative was available, so the fix was withheld."
    else:
        notes = "Verified-failed memory was present; no candidate fix repeated it."

    return result, {"triggered": bool(blocked), "blocked": blocked, "withheld": withheld, "notes": notes}
