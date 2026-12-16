from app.services.guardrail import apply_guardrail, meaningful_tokens
from tests.conftest import SAMPLE_INCIDENT, success_memory
from app.services.evidence import build_evidence


def failed_exact_memory():
    raw = success_memory("mem-failed-exact")
    raw["metadata"]["outcome"] = "verified_failed"
    raw["metadata"]["solution_title"] = "Increase pg pool max to 100 and restart the API pods"
    raw["metadata"]["solution_summary"] = "Set pg pool max to 100 in the pool config and restart the API pods."
    raw["metadata"]["solution_steps"] = "Edit pool config max 100 | Restart API pods"
    raw["metadata"]["failure_notes"] = "Timeouts increased because the leak was still present."
    return build_evidence([raw], SAMPLE_INCIDENT)[0]


def make_parsed(recommended, alternatives=None):
    return {
        "root_cause": {"summary": "Pool exhausted", "category": "resource_exhaustion", "confidence": 0.7, "reasoning": ""},
        "recommended_fix": recommended,
        "alternative_fixes": alternatives or [],
        "avoided_solutions": [],
        "cited_memory_ids": [],
        "version_notes": "",
    }


def test_meaningful_tokens_drops_stopwords():
    tokens = meaningful_tokens("Restart the service and set pool max to 100")
    assert "pool" in tokens
    assert "max" in tokens
    assert "100" in tokens
    assert "the" not in tokens
    assert "restart" not in tokens


def test_blocked_recommended_fix_is_promoted_from_alternative():
    memory = failed_exact_memory()
    blocked_fix = {
        "title": "Increase pg pool max to 100 and restart the API pods",
        "summary": "Set pg pool max to 100 in the pool config and restart the API pods.",
        "steps": ["Edit pool config max 100", "Restart API pods"],
        "commands": [],
        "verification": [],
    }
    good_fix = {
        "title": "Release the client in finally",
        "summary": "Wrap queries in try/finally and call client.release().",
        "steps": ["Use try/finally", "Release the client", "Set idleTimeoutMillis"],
        "commands": [],
        "verification": [],
    }
    parsed, report = apply_guardrail(make_parsed(blocked_fix, [good_fix]), [memory])
    assert report["triggered"] is True
    assert report["withheld"] is False
    assert parsed["recommended_fix"]["title"] == "Release the client in finally"
    assert parsed["alternative_fixes"] == []
    assert len(report["blocked"]) == 1
    assert report["blocked"][0]["memory_id"] == "mem-failed-exact"
    assert parsed["avoided_solutions"][0]["memory_id"] == "mem-failed-exact"
    assert "Blocked by guardrail" in parsed["avoided_solutions"][0]["reason"]


def test_all_candidates_blocked_withholds_fix():
    memory = failed_exact_memory()
    blocked = {
        "title": "Increase pg pool max to 100 and restart the API pods",
        "summary": "Set pg pool max to 100 in the pool config and restart the API pods.",
        "steps": ["Edit pool config max 100", "Restart API pods"],
        "commands": [],
        "verification": [],
    }
    parsed, report = apply_guardrail(make_parsed(blocked, [dict(blocked)]), [memory])
    assert report["triggered"] is True
    assert report["withheld"] is True
    assert parsed["recommended_fix"] is None
    assert parsed["alternative_fixes"] == []
    assert len(report["blocked"]) == 2
    assert "withheld" in report["notes"]


def test_failed_fix_from_other_major_version_is_not_blocked():
    raw = success_memory("mem-failed-old")
    raw["metadata"]["outcome"] = "verified_failed"
    raw["metadata"]["version"] = "12.0.0"  # different major version from incident 18.x
    raw["metadata"]["solution_title"] = "Increase pg pool max to 100 and restart the API pods"
    raw["metadata"]["solution_summary"] = "Set pg pool max to 100 in the pool config and restart the API pods."
    raw["metadata"]["solution_steps"] = "Edit pool config max 100 | Restart API pods"
    memory = build_evidence([raw], SAMPLE_INCIDENT)[0]
    assert memory["compatibility"] == "compatible"
    fix = {
        "title": "Increase pg pool max to 100 and restart the API pods",
        "summary": "Set pg pool max to 100 in the pool config and restart the API pods.",
        "steps": ["Edit pool config max 100", "Restart API pods"],
        "commands": [],
        "verification": [],
    }
    parsed, report = apply_guardrail(make_parsed(fix), [memory])
    assert report["triggered"] is False
    assert parsed["recommended_fix"]["title"] == fix["title"]


def test_no_failed_memory_means_no_trigger():
    success = build_evidence([success_memory()], SAMPLE_INCIDENT)[0]
    parsed, report = apply_guardrail(make_parsed({"title": "Any fix", "summary": "x", "steps": [], "commands": [], "verification": []}), [success])
    assert report["triggered"] is False
    assert report["withheld"] is False
    assert parsed["recommended_fix"]["title"] == "Any fix"


def test_unrelated_fix_is_not_blocked():
    memory = failed_exact_memory()
    fix = {
        "title": "Release the client in a finally block and cap idle timeout",
        "summary": "Fix the connection leak by releasing clients in finally and setting idleTimeoutMillis.",
        "steps": ["Use try/finally", "Call client.release()", "Set idleTimeoutMillis to 10000"],
        "commands": [],
        "verification": [],
    }
    parsed, report = apply_guardrail(make_parsed(fix), [memory])
    assert report["triggered"] is False
    assert parsed["recommended_fix"]["title"] == fix["title"]
