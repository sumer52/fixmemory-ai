"""Controlled benchmark: same model and prompt, with and without Hindsight memory."""

from __future__ import annotations

import json
import time
from typing import Any
from uuid import uuid4

from ..config import Settings
from ..errors import AppError, NotConfiguredError
from ..models import IncidentInput
from ..storage import now_iso
from .analysis import AnalysisService
from .datasets import DatasetService
from .hindsight import HindsightClient
from .memory import MemoryService
from .scoring import aggregate_metrics, build_delta, score_analysis


class BenchmarkService:
    def __init__(
        self,
        settings: Settings,
        analysis: AnalysisService,
        memory: MemoryService,
        hindsight: HindsightClient,
        storage: Any,
        datasets: DatasetService,
    ) -> None:
        self.settings = settings
        self.analysis = analysis
        self.memory = memory
        self.hindsight = hindsight
        self.storage = storage
        self.datasets = datasets

    def _require_datasets(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        history = self.datasets.history()
        evaluation = self.datasets.evaluation()
        if not history or not evaluation:
            raise AppError(
                "dataset_missing",
                "Dataset files are missing. Run scripts/generate_incidents.py first.",
                400,
            )
        return history, evaluation

    async def seed(self, limit: int | None = None) -> dict[str, Any]:
        history, _ = self._require_datasets()
        if not self.hindsight.configured:
            raise NotConfiguredError("Seeding memory needs Hindsight Cloud. Add HINDSIGHT_API_KEY on the server.")
        entries = history[: int(limit)] if limit else history
        return await self.memory.seed_history(entries, self.settings.bench_bank_id, event_type="benchmark_seed")

    async def run(
        self,
        limit: int | None = None,
        persist: bool = True,
        seed: bool = True,
        on_progress: Any = None,
    ) -> dict[str, Any]:
        history, evaluation = self._require_datasets()
        if not self.hindsight.configured:
            raise NotConfiguredError("The benchmark needs Hindsight Cloud. Add HINDSIGHT_API_KEY on the server.")
        if not self.analysis.groq.configured:
            raise NotConfiguredError("The benchmark needs Groq. Add GROQ_API_KEY on the server.")

        count = max(1, min(int(limit or self.settings.benchmark_eval_limit), len(evaluation)))
        sample = evaluation[:count]
        run_id = str(uuid4())
        started = time.perf_counter()

        if seed:
            seed_result = await self.memory.seed_history(history, self.settings.bench_bank_id, event_type="benchmark_seed")
        else:
            seed_result = {"seeded": 0, "chunks": 0, "usage": {}, "skipped": True}
        if on_progress:
            on_progress(f"seed: seeded={seed_result['seeded']} chunks={seed_result['chunks']}")

        rows: list[dict[str, Any]] = []
        for item in sample:
            item_id = item.get("id")
            incident = IncidentInput(**self.datasets.to_incident(item))
            ground_truth = item.get("ground_truth") or {}
            try:
                with_result = await self.analysis.analyze(
                    incident,
                    use_memory=True,
                    bank_id=self.settings.bench_bank_id,
                    persist=False,
                )
                if on_progress:
                    on_progress(f"{item_id}: with_hindsight done")
                without_result = await self.analysis.analyze(
                    incident,
                    use_memory=False,
                    bank_id=self.settings.bench_bank_id,
                    persist=False,
                )
            except AppError as exc:
                code = getattr(exc, "upstream_code", None)
                upstream = f", upstream_code={code}" if code else ""
                exc.details = list(getattr(exc, "details", []) or []) + [
                    f"Benchmark stopped at incident {item_id} (upstream_status={getattr(exc, 'upstream_status', None)}{upstream})."
                ]
                raise
            rows.append(
                {
                    "id": item.get("id"),
                    "title": item.get("title"),
                    "service": item.get("service"),
                    "family": item.get("family"),
                    "environment": item.get("environment"),
                    "version": item.get("version"),
                    "with_hindsight": score_analysis(with_result, ground_truth),
                    "without_hindsight": score_analysis(without_result, ground_truth),
                }
            )
            if on_progress:
                last = rows[-1]
                on_progress(
                    f"{item_id}: scored with={last['with_hindsight']['quality_score']} "
                    f"without={last['without_hindsight']['quality_score']}"
                )

        with_metrics = aggregate_metrics(rows, "with_hindsight")
        without_metrics = aggregate_metrics(rows, "without_hindsight")
        report: dict[str, Any] = {
            "id": run_id,
            "created_at": now_iso(),
            "status": "completed",
            "config": {
                "model": self.settings.groq_model,
                "hindsight_bank_id": self.settings.bench_bank_id,
                "history_seeded": seed_result["seeded"],
                "eval_count": len(sample),
                "dataset": "data/evaluation_incidents.json",
                "history_dataset": "data/synthetic_incidents.json",
                "data_type": "synthetic",
                "temperature": 0.1,
                "duration_ms": int((time.perf_counter() - started) * 1000),
            },
            "summary": {
                "sample_size": len(sample),
                "with_hindsight": with_metrics,
                "without_hindsight": without_metrics,
                "delta": build_delta(with_metrics, without_metrics),
                "seed": {
                    "seeded": seed_result["seeded"],
                    "chunks": seed_result["chunks"],
                    "usage": seed_result["usage"],
                },
                "limits": [
                    "Synthetic datasets: 24 history incidents and 12 held-out evaluation incidents.",
                    "One model run per incident per mode; no repeated sampling or confidence intervals.",
                    "Scores use keyword groups defined in the evaluation ground truth, not a human judge.",
                    "Results describe behavior on this small test set only and do not prove general performance.",
                ],
            },
            "per_incident": rows,
        }

        if persist:
            await self.storage.save_benchmark_run(report)
            try:
                out_path = self.settings.data_path / "benchmark_results.json"
                out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
            except OSError:
                # Render's filesystem may be ephemeral or read-only; the database copy is the source of truth.
                pass
        return report
