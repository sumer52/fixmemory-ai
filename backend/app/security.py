"""Secret redaction and safe text handling.

All incident text passes through these helpers before it is stored,
sent to Groq, or written to Hindsight.
"""

from __future__ import annotations

import re
from typing import Any

# Ordered list of (pattern, replacement). Earlier patterns win.
_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
        "[REDACTED_PRIVATE_KEY]",
    ),
    (
        re.compile(r"\b(?:hsk|gsk|sk|pk|rk|ghp|gho|ghu|ghs|ghr|github_pat|glpat|xox[baprs])_[A-Za-z0-9_\-]{8,}\b"),
        "[REDACTED_API_KEY]",
    ),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (
        re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{6,}\b"),
        "[REDACTED_JWT]",
    ),
    (re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9_\-\.=]{10,}"), r"\1 [REDACTED_TOKEN]"),
    (
        re.compile(
            r"(?i)\b(password|passwd|pwd|secret|api[_-]?key|access[_-]?key|client[_-]?secret|"
            r"auth[_-]?token|token|authorization)([\"']?\s*[:=]\s*[\"']?)([^\s\"',;]{4,})"
        ),
        r"\1\2[REDACTED_SECRET]",
    ),
    (
        re.compile(r"(?i)\b((?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|rediss|amqp|amqps)://[^:\s/@]+:)([^@\s/]+)(@)"),
        r"\1[REDACTED]\3",
    ),
    (re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
]


def sanitize_text(text: str | None, max_chars: int = 20000) -> tuple[str, int]:
    """Redact secrets in text and cap its length. Returns (clean_text, redacted_count)."""
    out = text or ""
    count = 0
    for pattern, replacement in _PATTERNS:
        out, hits = pattern.subn(replacement, out)
        count += hits
    if max_chars and len(out) > max_chars:
        out = out[:max_chars] + "\n...[truncated]"
    return out, count


def sanitize_incident(incident: Any, max_description_chars: int = 4000, max_log_chars: int = 20000) -> tuple[dict[str, str], int]:
    """Return a redacted copy of incident fields and the total redaction count.

    Accepts a pydantic model or a plain dict.
    """
    if hasattr(incident, "model_dump"):
        data = incident.model_dump()
    else:
        data = dict(incident)

    limits = {
        "title": 200,
        "description": max_description_chars,
        "error_logs": max_log_chars,
        "service": 100,
        "language": 50,
        "framework": 50,
        "dependency": 100,
        "version": 50,
        "environment": 30,
        "severity": 20,
        "reporter": 100,
    }
    clean: dict[str, str] = {}
    total = 0
    for key, limit in limits.items():
        value, hits = sanitize_text(str(data.get(key) or ""), limit)
        clean[key] = value
        total += hits
    return clean, total


def error_signature(error_logs: str, max_chars: int = 400) -> str:
    """Pick the most useful error lines from logs for a short summary."""
    keywords = (
        "error",
        "exception",
        "timeout",
        "timed out",
        "failed",
        "fatal",
        "refused",
        "denied",
        "exceeded",
        "panic",
        "traceback",
        "cannot",
        "unable",
        "heap",
        "out of memory",
        "oom",
        "killed",
        "econn",
        "eai_",
        "er_",
        "sqlstate",
        "no such file",
        "noauth",
        "eADDINUSE",
        "enotfound",
        "eacces",
    )
    lines = [line.strip() for line in (error_logs or "").splitlines() if line.strip()]
    picked: list[str] = []
    for line in lines:
        lowered = line.lower()
        if any(key in lowered for key in keywords):
            picked.append(line)
        if len(picked) >= 6:
            break
    if not picked:
        picked = lines[:4]
    signature = " | ".join(picked)
    return signature[:max_chars]
