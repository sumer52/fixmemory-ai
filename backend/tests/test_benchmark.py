import copy
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.errors import NotConfiguredError
from app.main import create_app
from tests.conftest import DEFAULT_ANALYSIS, REPO_ROOT, SAMPLE_INCIDENT, FakeGroq, FakeHindsight, success_memory

DATA_SOURCE = REPO_ROOT / "data"


def copy_datasets(tmp_path: Path) -> Path:
    target = tmp_path / "data"
    target.mkdir(parents=True, exist_ok=True)
    for name in ("synthetic_incidents.json", "evaluation_incidents.json"):
        source = DATA_SOURCE / name
        if not source.exists():
            pytest.skip(f"{name} not generated yet")
        shutil.copy(source, target / name)
    return target


def analysis_stub(root_summary: str, fix_title: str, *, evidence=None, cited=None, alternatives=None, use_memory=True):
    return {
        "use_memory": use_memory,
        "mode": "with_hindsight" if use_memory else "without_hindsight",
        "root_cause": {"summary": root_summary, "reasoning": "", "category": "x", "confidence": 0.6},
        "recommended_fix": {"title": fix_title, "summary": fix_title, "steps": [fix_title], "commands": [], "verification": []},
        "alternative_fixes": alternatives or [],
        "evidence": evidence or [],
        "cited_memory_ids": cited or [],
        "guardrail": {"triggered": False},
        "timings": {"total_ms": 100},
        "llm": {"usage": {"total_tokens": 500}},
    }


def test_score_analysis_rewards_groundtruth_and_penalises_forbidden():
    ground_truth = {
        "root_cause_keyword_groups": [["pool", "connection pool"], ["leak", "not released"]],
        "fix_keyword_groups": [["finally", "release"], ["idleTimeoutMillis", "idle timeout"]],
        "forbidden_fix_keyword_groups": [["pool max", "pool_max"]],
    }
    good = analysis_stub(
        "The connection pool is exhausted by a client leak that is not released on errors.",
        "Release the client in finally and set idleTimeoutMillis to 10000.",
        evidence=[{"id": "mem-1"}],
        cited=["mem-1"],
    )
    score = __import__("app.services.scoring", fromlist=["score_analysis"]).score_analysis(good, ground_truth)
    assert score["root_cause_match"] == 1.0
    assert score["fix_relevance"] == 1.0
    assert score["quality_score"] == 1.0
    assert score["forbidden_fix_avoided"] is True
    assert score["grounded_citations"] is True
    assert score["tokens"] == 500

    bad = analysis_stub(
        "Something is slow.",
        "Increase pool max to 200 and restart.",
        evidence=[{"id": "mem-1"}],
        cited=["mem-unknown"],
    )
    bad_score = __import__("app.services.scoring", fromlist=["score_analysis"]).score_analysis(bad, ground_truth)
    assert bad_score["root_cause_match"] == 0.0
    assert bad_score["fix_relevance"] == 0.0
    assert bad_score["forbidden_fix_avoided"] is False
    assert bad_score["grounded_citations"] is False

    baseline = analysis_stub("No memory here.", "Try a restart.", use_memory=False)
    baseline_score = __import__("app.services.scoring", fromlist=["score_analysis"]).score_analysis(baseline, ground_truth)
    assert baseline_score["grounded_citations"] is None
    assert baseline_score["forbidden_fix_avoided"] is True  # no forbidden terms present


def test_aggregate_and_delta_math():
    from app.services.scoring import aggregate_metrics, build_delta

    rows = [
        {
            "with_hindsight": {
                "root_cause_match": 1.0, "fix_relevance": 0.5, "quality_score": 0.75, "forbidden_fix_avoided": True,
                "grounded_citations": True, "guardrail_triggered": True, "recalled_failed_exact": True,
                "recalled_success_relevant": True, "latency_ms": 200, "tokens": 1000, "evidence_count": 2,
            },
            "without_hindsight": {
                "root_cause_match": 0.5, "fix_relevance": 0.0, "quality_score": 0.25, "forbidden_fix_avoided": False,
                "grounded_citations": None, "guardrail_triggered": False, "recalled_failed_exact": False,
                "recalled_success_relevant": False, "latency_ms": 100, "tokens": 600, "evidence_count": 0,
            },
        },
        {
            "with_hindsight": {
                "root_cause_match": 0.0, "fix_relevance": 1.0, "quality_score": 0.5, "forbidden_fix_avoided": None,
                "grounded_citations": False, "guardrail_triggered": False, "recalled_failed_exact": False,
                "recalled_success_relevant": False, "latency_ms": 400, "tokens": 1400, "evidence_count": 0,
            },
            "without_hindsight": {
                "root_cause_match": 0.0, "fix_relevance": 0.5, "quality_score": 0.25, "forbidden_fix_avoided": None,
                "grounded_citations": None, "guardrail_triggered": False, "recalled_failed_exact": False,
                "recalled_success_relevant": False, "latency_ms": 300, "tokens": 800, "evidence_count": 0,
            },
        },
    ]
    with_metrics = aggregate_metrics(rows, "with_hindsight")
    without_metrics = aggregate_metrics(rows, "without_hindsight")
    assert with_metrics["n"] == 2
    assert with_metrics["root_cause_match"] == 0.5
    assert with_metrics["fix_relevance"] == 0.75
    assert with_metrics["quality_score"] == 0.625
    assert with_metrics["forbidden_fix_avoidance"] == 1.0
    assert with_metrics["forbidden_fix_cases"] == 1
    assert with_metrics["grounded_citation_rate"] == 0.5
    assert with_metrics["memory_hit_rate"] == 0.5
    assert with_metrics["guardrail_triggers"] == 1
    assert with_metrics["failed_fix_recalled_cases"] == 1
    assert with_metrics["avg_latency_ms"] == 300.0
    assert with_metrics["avg_tokens"] == 1200.0
    assert without_metrics["forbidden_fix_avoidance"] == 0.0
    delta = build_delta(with_metrics, without_metrics)
    assert delta["quality_score"] == 0.375
    assert delta["forbidden_fix_avoidance"] == 1.0
    assert delta["avg_latency_ms"] == 100.0


def test_dataset_files_are_valid_and_separate():
    if not (DATA_SOURCE / "synthetic_incidents.json").exists():
        pytest.skip("datasets not generated yet")
    history = json.loads((DATA_SOURCE / "synthetic_incidents.json").read_text(encoding="utf-8"))
    evaluation = json.loads((DATA_SOURCE / "evaluation_incidents.json").read_text(encoding="utf-8"))
    assert len(history) == 80
    assert len(evaluation) == 20
    history_ids = {item["id"] for item in history}
    eval_ids = {item["id"] for item in evaluation}
    assert history_ids.isdisjoint(eval_ids)
    assert len(history_ids) == 80 and len(eval_ids) == 20
    assert len({item["family"] for item in history}) == 8
    for item in history:
        assert item["verified_outcome"] in ("success", "failed")
        for field in ("title", "error_logs", "service", "version", "environment", "verified_root_cause", "fix_title", "fix_summary"):
            assert item.get(field), f"history {item['id']} missing {field}"
        if item["verified_outcome"] == "failed":
            assert item.get("failure_notes")
    forbidden_cases = 0
    for item in evaluation:
        for field in ("title", "error_logs", "service", "version", "environment"):
            assert item.get(field), f"eval {item['id']} missing {field}"
        gt = item["ground_truth"]
        assert gt["root_cause_keyword_groups"]
        assert gt["fix_keyword_groups"]
        if gt.get("forbidden_fix_keyword_groups"):
            forbidden_cases += 1
    assert forbidden_cases >= 4


def test_benchmark_run_end_to_end_with_fake_upstreams(settings, tmp_path):
    data_dir = copy_datasets(tmp_path)
    test_settings = settings.model_copy(update={"data_dir": str(data_dir)})
    fake_hindsight = FakeHindsight()
    fake_groq = FakeGroq()
    fake_hindsight.recall_results = [success_memory("mem-success-1")]
    app = create_app(test_settings, hindsight_transport=fake_hindsight.transport, groq_transport=fake_groq.transport)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/api/benchmark/run", json={"limit": 2})
        assert response.status_code == 200, response.text
        report = response.json()
        assert report["status"] == "completed"
        assert report["config"]["eval_count"] == 2
        assert report["config"]["history_seeded"] == 80
        assert report["config"]["hindsight_bank_id"] == "test-bank-bench"
        assert len(report["per_incident"]) == 2
        summary = report["summary"]
        assert summary["sample_size"] == 2
        assert summary["with_hindsight"]["n"] == 2
        assert summary["with_hindsight"]["memory_hit_rate"] == 1.0
        assert summary["with_hindsight"]["grounded_citation_rate"] == 1.0
        assert summary["without_hindsight"]["n"] == 2
        assert "quality_score" in summary["delta"]
        # Seeding 80 records in chunks of 6
        assert fake_hindsight.calls["retain"] == 14
        assert fake_hindsight.calls["recall"] == 2  # memory off does not call recall
        # 2 incidents x 2 modes = 4 Groq calls
        assert len(fake_groq.requests) == 4
        # Persisted in storage and written to the temp data dir only
        latest = client.get("/api/benchmark/latest").json()
        assert latest["status"] == "completed"
        assert latest["report"]["id"] == report["id"]
        assert (data_dir / "benchmark_results.json").exists()
        saved = json.loads((data_dir / "benchmark_results.json").read_text(encoding="utf-8"))
        assert saved["summary"]["sample_size"] == 2
        assert latest["report"]["summary"]["limits"]  # honesty notes stored
        datasets = client.get("/api/benchmark/datasets").json()
        assert datasets["history"]["count"] == 80
        assert datasets["evaluation"]["count"] == 20
        assert datasets["evaluation"]["forbidden_fix_cases"] >= 4
        samples = client.get("/api/demo/samples").json()
        assert samples["count"] == 6
        assert samples["items"][0]["has_forbidden_fix_case"] is True


def test_benchmark_is_blocked_without_hindsight_key(settings, tmp_path):
    data_dir = copy_datasets(tmp_path)
    no_key = settings.model_copy(update={"hindsight_api_key": "", "data_dir": str(data_dir)})
    fake_hindsight = FakeHindsight()
    app = create_app(no_key, hindsight_transport=fake_hindsight.transport, groq_transport=FakeGroq().transport)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/api/benchmark/run", json={"limit": 2})
        assert response.status_code == 503
        body = response.json()
        assert body["error"]["code"] == "not_configured"
        assert fake_hindsight.requests == []
        assert not (data_dir / "benchmark_results.json").exists()
        latest = client.get("/api/benchmark/latest").json()
        assert latest["status"] == "not_run"
        assert latest["report"] is None


def test_benchmark_seed_only_needs_hindsight(settings, tmp_path):
    data_dir = copy_datasets(tmp_path)
    no_groq = settings.model_copy(update={"groq_api_key": "", "data_dir": str(data_dir)})
    fake_hindsight = FakeHindsight()
    app = create_app(no_groq, hindsight_transport=fake_hindsight.transport, groq_transport=FakeGroq().transport)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/api/benchmark/run", json={"limit": 1})
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "not_configured"
        assert fake_hindsight.calls["retain"] == 0


async def test_seed_history_is_idempotent_by_document_id(settings, tmp_path):
    from app.services.hindsight import HindsightClient
    from app.services.memory import MemoryService
    from app.storage import SQLiteStorage

    fake_hindsight = FakeHindsight()
    storage = SQLiteStorage(tmp_path / "seed.db")
    await storage.init()
    hindsight = HindsightClient(settings, transport=fake_hindsight.transport)
    memory = MemoryService(settings, hindsight, storage)
    entries = json.loads((DATA_SOURCE / "synthetic_incidents.json").read_text(encoding="utf-8"))[:7]
    first = await memory.seed_history(entries, "seed-bank")
    second = await memory.seed_history(entries, "seed-bank")
    assert first["seeded"] == 7
    assert second["seeded"] == 7
    assert first["chunks"] == 2
    first_ids = [payload["items"][0]["document_id"] for payload in fake_hindsight.retain_payloads]
    assert all(doc_id.startswith("fixmemory-history-hist-") for doc_id in first_ids)
    metadata_outcomes = {item["metadata"]["outcome"] for payload in fake_hindsight.retain_payloads for item in payload["items"]}
    assert "verified_success" in metadata_outcomes
    assert "verified_failed" in metadata_outcomes
    events = await storage.list_memory_events()
    assert len(events) == 2
    await hindsight.aclose()
    await storage.close()
