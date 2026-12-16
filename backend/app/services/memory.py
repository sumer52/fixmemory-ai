"""Learning loop: turn human-verified feedback into Hindsight Retain records."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from ..config import Settings
from ..errors import AppError, HindsightError, NotConfiguredError
from ..security import error_signature
from ..storage import now_iso
from .evidence import build_evidence
from .hindsight import NOT_CONFIGURED, HindsightClient

OUTCOME_VALUE = {"success": "verified_success", "failed": "verified_failed", "partial": "partial"}
OUTCOME_WORD = {"success": "VERIFIED_SUCCESS", "failed": "VERIFIED_FAILED", "partial": "PARTIAL"}


class MemoryService:
    def __init__(self, settings: Settings, hindsight: HindsightClient, storage: Any) -> None:
        self.settings = settings
        self.hindsight = hindsight
        self.storage = storage

    def build_feedback_item(self, incident: dict[str, Any], analysis: dict[str, Any], feedback: dict[str, Any]) -> dict[str, Any]:
        """Build one Hindsight retain item from verified feedback.

        Metadata values are all strings because Hindsight drops null values
        and stores metadata as string pairs.
        """
        outcome_key = str(feedback.get("outcome") or "partial")
        if outcome_key not in OUTCOME_VALUE:
            outcome_key = "partial"
        outcome = OUTCOME_VALUE[outcome_key]
        word = OUTCOME_WORD[outcome_key]

        root = analysis.get("root_cause") if isinstance(analysis.get("root_cause"), dict) else {}
        fix = analysis.get("recommended_fix") if isinstance(analysis.get("recommended_fix"), dict) else {}
        steps = [str(step).strip() for step in (fix.get("steps") or []) if str(step).strip()][:12]
        applied = str(feedback.get("applied_fix") or "").strip()
        notes = str(feedback.get("notes") or "").strip()

        if outcome_key == "failed":
            title = (str(fix.get("title") or "").strip() or "Fix tried by the developer")[:200]
            summary = applied or str(fix.get("summary") or "").strip() or "The developer reported that the fix did not resolve the incident."
        else:
            title = (str(fix.get("title") or "").strip() or ("Fix applied by the developer" if applied else "Fix for the incident"))[:200]
            summary = applied or str(fix.get("summary") or "").strip() or "The developer confirmed the fix."
        if applied and outcome_key == "failed" and applied != summary:
            summary = f"{summary} | Developer applied: {applied}"

        service = str(incident.get("service") or "")
        environment = str(incident.get("environment") or "")
        version = str(incident.get("version") or "")
        language = str(incident.get("language") or "")
        framework = str(incident.get("framework") or "")
        dependency = str(incident.get("dependency") or "")
        severity = str(incident.get("severity") or "")
        root_cause_summary = str(root.get("summary") or "Not recorded")
        root_cause_category = str(root.get("category") or "unknown")
        signature = error_signature(str(incident.get("error_logs") or ""), 400)
        feedback_id = str(feedback.get("id") or "")
        recorded_at = str(feedback.get("created_at") or now_iso())
        document_id = f"fixmemory-feedback-{feedback_id}"

        if outcome_key == "success":
            outcome_line = f"{word} — a developer verified that this fix resolved the incident."
            lesson = (
                f"Verified successful fix for {service or 'the service'} on {environment or 'this environment'} "
                f"(major version {version or 'unknown'}): {title}. Reuse it when the stack, environment and major version match."
            )
        elif outcome_key == "failed":
            outcome_line = f"{word} — a developer verified that this fix did NOT resolve the incident."
            lesson = (
                f"Verified failed fix for {service or 'the service'} on {environment or 'this environment'} "
                f"(major version {version or 'unknown'}): {title}. Do not recommend it again for the same environment "
                f"and major version without new evidence. {notes}"
            ).strip()
        else:
            outcome_line = f"{word} — a developer reported a partial or mixed result from this fix."
            lesson = (
                f"Partial result for {service or 'the service'} on {environment or 'this environment'} "
                f"(major version {version or 'unknown'}): {title}. Treat as weak evidence."
            )

        steps_text = "; ".join(f"{index}) {step}" for index, step in enumerate(steps, start=1)) or "Not provided"
        content_lines = [
            "FixMemory AI verified incident learning record (schema v1).",
            f"Incident: {incident.get('title') or 'Untitled incident'}",
            (
                f"Service: {service or 'unknown'} | Language: {language or 'unknown'} | Framework: {framework or 'unknown'} | "
                f"Dependency: {dependency or 'unknown'} | Version: {version or 'unknown'} | "
                f"Environment: {environment or 'unknown'} | Severity: {severity or 'unknown'}"
            ),
            f"Error signature: {signature or 'Not provided'}",
            f"Verified root cause: {root_cause_summary}",
            f"Root cause category: {root_cause_category}",
            f"Applied solution title: {title}",
            f"Solution summary: {summary}",
            f"Solution steps: {steps_text}",
            f"Outcome: {outcome_line}",
            f"Developer notes: {notes or 'None'}",
            f"Lesson: {lesson}",
        ]
        content = "\n".join(content_lines)[:12000]

        metadata: dict[str, str] = {
            "source": "fixmemory-ai",
            "schema_version": "1",
            "incident_id": str(incident.get("id") or ""),
            "feedback_id": feedback_id,
            "service": service,
            "language": language,
            "framework": framework,
            "dependency": dependency,
            "version": version,
            "environment": environment,
            "severity": severity,
            "outcome": outcome,
            "root_cause": root_cause_summary[:800],
            "root_cause_category": root_cause_category[:80],
            "solution_title": title,
            "solution_summary": summary[:1200],
            "solution_steps": " | ".join(steps)[:2000],
            "failure_notes": notes[:800] if outcome_key == "failed" else "",
            "lesson": lesson[:500],
            "recorded_at": recorded_at,
        }
        tags = ["fixmemory", f"outcome:{outcome}"]
        if environment:
            tags.append(f"env:{environment}")
        if service:
            tags.append(f"service:{service}")
        context = "verified failed-fix record" if outcome_key == "failed" else "verified incident resolution record"

        item = {
            "content": content,
            "context": context,
            "timestamp": recorded_at,
            "document_id": document_id,
            "tags": tags,
            "observation_scopes": "shared",
            "metadata": {key: str(value) for key, value in metadata.items() if value is not None},
        }
        return {
            "item": item,
            "document_id": document_id,
            "outcome": outcome,
            "content": content,
            "metadata": item["metadata"],
            "tags": tags,
        }

    async def sync_feedback(self, feedback_id: str) -> dict[str, Any]:
        """Store one feedback record in Hindsight. Never raises on upstream failure; saves pending state."""
        feedback = await self.storage.get_feedback(feedback_id)
        if not feedback:
            raise AppError("not_found", "Feedback was not found.", 404)
        if feedback.get("hindsight_synced"):
            return {
                "feedback": feedback,
                "memory_event": None,
                "message": "This feedback is already stored in Hindsight memory.",
            }

        incident = await self.storage.get_incident(feedback["incident_id"]) or {}
        analysis: dict[str, Any] | None = None
        if feedback.get("analysis_id"):
            row = await self.storage.get_analysis(feedback["analysis_id"])
            if row and isinstance(row.get("result"), dict):
                analysis = row["result"]
        record = self.build_feedback_item(incident, analysis or {}, feedback)

        event_base: dict[str, Any] = {
            "id": str(uuid4()),
            "feedback_id": feedback_id,
            "incident_id": feedback.get("incident_id"),
            "created_at": now_iso(),
            "document_id": record["document_id"],
            "content": record["content"],
            "metadata": record["metadata"],
        }

        if not self.hindsight.configured:
            error = f"{NOT_CONFIGURED} Feedback is saved and can be retried later."
            updated = await self.storage.update_feedback(feedback_id, {"hindsight_synced": False, "sync_error": error})
            event = await self.storage.create_memory_event(
                {**event_base, "event_type": "retain_failed", "status": "pending", "error": error}
            )
            return {
                "feedback": updated or feedback,
                "memory_event": event,
                "message": "Feedback saved. Memory sync is pending until Hindsight is configured.",
            }

        try:
            response = await self.hindsight.retain(self.settings.hindsight_bank_id, [record["item"]])
        except HindsightError as exc:
            updated = await self.storage.update_feedback(feedback_id, {"hindsight_synced": False, "sync_error": exc.message})
            event = await self.storage.create_memory_event(
                {**event_base, "event_type": "retain_failed", "status": "pending", "error": exc.message}
            )
            return {
                "feedback": updated or feedback,
                "memory_event": event,
                "message": "Feedback saved, but the memory write failed. Use retry to sync again.",
            }

        updated = await self.storage.update_feedback(
            feedback_id,
            {
                "hindsight_synced": True,
                "sync_error": None,
                "retain_usage": response.get("usage") or {},
            },
        )
        event = await self.storage.create_memory_event(
            {**event_base, "event_type": "retain_success", "status": "synced", "error": None}
        )
        return {
            "feedback": updated or feedback,
            "memory_event": event,
            "message": "Verified lesson stored in Hindsight memory.",
        }

    async def recall_history(
        self,
        query: str,
        *,
        service: str = "",
        version: str = "",
        environment: str = "",
        limit: int = 8,
        budget: str | None = None,
    ) -> dict[str, Any]:
        """Retrieve ranked historical incident evidence from Hindsight without running an analysis.

        Compatibility (exact, compatible, mismatch, unknown) is computed against the
        optional service, version and environment passed by the caller. Hindsight errors
        stay as safe HindsightError responses (502/504), never raw upstream bodies.
        """
        clean_query = (query or "").strip()
        if len(clean_query) < 2:
            raise AppError("validation_error", "Recall query must have at least 2 characters.", 422)
        if not self.hindsight.configured:
            raise NotConfiguredError(f"{NOT_CONFIGURED} Historical memory search needs a Hindsight key.")
        recall = await self.hindsight.recall(
            self.settings.hindsight_bank_id,
            clean_query,
            budget=budget or self.settings.hindsight_recall_budget,
            max_tokens=self.settings.recall_max_tokens,
        )
        context = {
            "service": (service or "").strip(),
            "version": (version or "").strip(),
            "environment": (environment or "").strip(),
        }
        max_items = max(1, min(int(limit or 8), 20))
        items = build_evidence(recall["results"], context, max_items=max_items)
        if context["service"]:
            service_lower = context["service"].lower()
            # Put records for the requested service first, keep the rest as related evidence.
            items.sort(key=lambda item: 0 if str(item.get("service") or "").lower() == service_lower else 1)
        warnings: list[str] = []
        if not items:
            warnings.append("Hindsight recall returned no relevant memory for this query.")
        return {
            "query": clean_query,
            "context": context,
            "bank_id": self.settings.hindsight_bank_id,
            "items": items,
            "count": len(items),
            "raw_count": recall["count"],
            "latency_ms": recall["latency_ms"],
            "warnings": warnings,
        }

    def _history_record(self, entry: dict[str, Any]) -> dict[str, Any]:
        outcome_key = "failed" if str(entry.get("verified_outcome") or "").lower() == "failed" else "success"
        incident_like = {
            "id": f"history-{entry.get('id', '')}",
            "title": entry.get("title", ""),
            "description": entry.get("description", ""),
            "error_logs": entry.get("error_logs", ""),
            "service": entry.get("service", ""),
            "language": entry.get("language", ""),
            "framework": entry.get("framework", ""),
            "dependency": entry.get("dependency", ""),
            "version": entry.get("version", ""),
            "environment": entry.get("environment", ""),
            "severity": entry.get("severity", "high"),
        }
        analysis_like = {
            "root_cause": {
                "summary": entry.get("verified_root_cause", ""),
                "category": entry.get("root_cause_category", "unknown"),
            },
            "recommended_fix": {
                "title": entry.get("fix_title", ""),
                "summary": entry.get("fix_summary", ""),
                "steps": entry.get("fix_steps") or [],
            },
        }
        feedback_like = {
            "id": f"history-{entry.get('id', '')}",
            "outcome": outcome_key,
            "applied_fix": "",
            "notes": entry.get("failure_notes", "") if outcome_key == "failed" else entry.get("lesson", ""),
            "created_at": entry.get("recorded_at") or now_iso(),
        }
        record = self.build_feedback_item(incident_like, analysis_like, feedback_like)
        document_id = f"fixmemory-history-{entry.get('id', '')}"
        record["item"]["document_id"] = document_id
        record["item"]["metadata"]["feedback_id"] = f"history-{entry.get('id', '')}"
        record["item"]["metadata"]["source"] = "fixmemory-synthetic-history"
        record["item"]["metadata"]["outcome"] = OUTCOME_VALUE[outcome_key]
        record["document_id"] = document_id
        return record

    async def seed_history(self, entries: list[dict[str, Any]], bank_id: str, event_type: str = "seed_history") -> dict[str, Any]:
        """Retain synthetic history records into a bank. Idempotent by document_id."""
        if not self.hindsight.configured:
            raise NotConfiguredError(f"{NOT_CONFIGURED} Seeding needs a Hindsight key.")
        if not entries:
            raise AppError("empty_seed", "No history entries were given to seed.", 400)
        records = [self._history_record(entry) for entry in entries]
        items = [record["item"] for record in records]
        usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
        seeded = 0
        chunks = 0
        for start in range(0, len(items), 6):
            chunk = items[start : start + 6]
            response = await self.hindsight.retain(bank_id, chunk)
            chunks += 1
            seeded += len(chunk)
            chunk_usage = response.get("usage") or {}
            for key in usage:
                usage[key] += int(chunk_usage.get(key) or 0)

        event = await self.storage.create_memory_event(
            {
                "id": str(uuid4()),
                "feedback_id": None,
                "incident_id": None,
                "created_at": now_iso(),
                "event_type": event_type,
                "document_id": records[0]["document_id"] if records else None,
                "content": f"Seeded {seeded} synthetic history incidents into Hindsight bank '{bank_id}'.",
                "metadata": {"bank_id": bank_id, "count": seeded, "ids": [entry.get("id") for entry in entries]},
                "status": "synced",
                "error": None,
            }
        )
        return {
            "seeded": seeded,
            "chunks": chunks,
            "bank_id": bank_id,
            "usage": usage,
            "document_ids": [record["document_id"] for record in records],
            "event_id": event["id"],
        }
