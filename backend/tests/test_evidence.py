from app.services.evidence import build_evidence, compute_compatibility, format_evidence_for_prompt, normalize_outcome, parse_major
from tests.conftest import SAMPLE_INCIDENT, success_memory


def test_parse_major_handles_common_versions():
    assert parse_major("18.17.0") == 18
    assert parse_major("v20") == 20
    assert parse_major("node:16.20.2") == 16
    assert parse_major("") is None
    assert parse_major(None) is None


def test_normalize_outcome_aliases():
    assert normalize_outcome("verified_success") == "verified_success"
    assert normalize_outcome("success") == "verified_success"
    assert normalize_outcome("failed") == "verified_failed"
    assert normalize_outcome("weird-value") == "unverified"
    assert normalize_outcome(None) == "unverified"


def test_compatibility_matrix():
    assert compute_compatibility("production", "18.17.0", "production", "18.20.1") == "exact"
    assert compute_compatibility("production", "18.17.0", "staging", "18.20.1") == "compatible"
    assert compute_compatibility("production", "18.17.0", "production", "16.20.2") == "compatible"
    assert compute_compatibility("production", "18.17.0", "staging", "16.20.2") == "mismatch"
    assert compute_compatibility("production", "18.17.0", "", "") == "unknown"
    assert compute_compatibility("production", "18.17.0", "production", "") == "compatible"
    assert compute_compatibility("production", "18.17.0", "", "20.0.0") == "unknown"
    assert compute_compatibility("production", "", "staging", "") == "unknown"


def test_build_evidence_ranks_success_exact_first_then_failed_exact():
    failed_exact = success_memory("mem-failed-exact")
    failed_exact["metadata"]["outcome"] = "verified_failed"
    failed_exact["metadata"]["solution_title"] = "Increase pool max to 100"
    failed_exact["metadata"]["solution_summary"] = "Set pool max to 100 and restart pods."
    failed_exact["scores"]["final"] = 0.5
    other_env_success = success_memory("mem-success-other")
    other_env_success["metadata"]["environment"] = "staging"
    other_env_success["metadata"]["version"] = "16.20.0"
    other_env_success["scores"]["final"] = 0.99
    exact_success = success_memory("mem-success-exact")
    exact_success["scores"]["final"] = 0.4

    evidence = build_evidence([failed_exact, other_env_success, exact_success], SAMPLE_INCIDENT)
    ids = [item["id"] for item in evidence]
    assert ids == ["mem-success-exact", "mem-failed-exact", "mem-success-other"]
    assert evidence[0]["compatibility"] == "exact"
    assert evidence[0]["outcome"] == "verified_success"
    assert evidence[1]["outcome"] == "verified_failed"
    assert evidence[1]["compatibility"] == "exact"
    assert "Do not repeat" in evidence[1]["relevance_reason"]
    assert evidence[2]["compatibility"] == "mismatch"
    assert evidence[0]["score"] == 0.4


def test_build_evidence_respects_cap_and_deduplicates():
    items = []
    for index in range(12):
        items.append(success_memory(f"mem-{index}"))
    items.append(success_memory("mem-0"))
    evidence = build_evidence(items, SAMPLE_INCIDENT, max_items=8)
    assert len(evidence) == 8
    assert len({item["id"] for item in evidence}) == 8


def test_build_evidence_keeps_applicable_failed_memory_under_cap():
    successes = []
    for index in range(8):
        item = success_memory(f"mem-success-{index}")
        item["document_id"] = f"doc-success-{index}"
        item["scores"]["final"] = 0.99 - index * 0.01
        successes.append(item)
    failed = success_memory("mem-failed")
    failed["document_id"] = "doc-failed"
    failed["metadata"]["outcome"] = "verified_failed"
    failed["scores"]["final"] = 0.1
    evidence = build_evidence(successes + [failed], SAMPLE_INCIDENT, max_items=6)
    ids = [item["id"] for item in evidence]
    assert len(evidence) == 6
    assert "mem-failed" in ids
    assert ids.count("mem-failed") == 1
    # The failed memory takes one slot; the rest are the highest-ranked successes.
    assert ids[0] == "mem-success-0"
    assert ids[-1] == "mem-failed"


def test_missing_outcome_is_unverified():
    raw = success_memory("mem-x")
    del raw["metadata"]["outcome"]
    evidence = build_evidence([raw], SAMPLE_INCIDENT)
    assert evidence[0]["outcome"] == "unverified"
    assert "not verified" in evidence[0]["relevance_reason"]


def test_format_evidence_for_prompt_contains_ids_and_warning():
    raw = success_memory("mem-fail")
    raw["metadata"]["outcome"] = "verified_failed"
    raw["metadata"]["failure_notes"] = "Pool max increase made timeouts worse."
    failed = build_evidence([raw], SAMPLE_INCIDENT)[0]
    text = format_evidence_for_prompt([failed])
    assert "MEMORY EVIDENCE (1 records)" in text
    assert "id=mem-fail" in text
    assert "outcome=verified_failed" in text
    assert "failure_notes: Pool max increase made timeouts worse." in text


def test_format_evidence_for_empty_list_states_none():
    text = format_evidence_for_prompt([])
    assert "none" in text.lower()
    assert "Do not cite any memory ID" in text
