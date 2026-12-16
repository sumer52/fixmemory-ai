from app.security import error_signature, sanitize_incident, sanitize_text
from tests.conftest import SAMPLE_INCIDENT


def test_api_keys_are_redacted():
    text = "key hsk_abcdef1234567890 and gsk_zzzzzzzzzzzzzzzz and sk_live_1234567890abcdef"
    clean, count = sanitize_text(text)
    assert count == 3
    assert "hsk_abcdef" not in clean
    assert "gsk_zzzz" not in clean
    assert "sk_live" not in clean
    assert clean.count("[REDACTED_API_KEY]") == 3


def test_jwt_bearer_and_private_key_are_redacted():
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.abcdefghijklmno"
    text = f"Authorization: Bearer {jwt}\n-----BEGIN RSA PRIVATE KEY-----\nabcdef\n-----END RSA PRIVATE KEY-----"
    clean, count = sanitize_text(text)
    assert count >= 2
    assert "eyJhbGciOiJIUzI1NiJ9" not in clean
    assert "BEGIN RSA PRIVATE KEY" not in clean


def test_password_assignments_and_connection_strings_are_redacted():
    text = 'password=hunter2 api_key: "supersecretvalue" DB=postgres://admin:topsecret@db.internal:5432/app'
    clean, count = sanitize_text(text)
    assert count >= 3
    assert "hunter2" not in clean
    assert "supersecretvalue" not in clean
    assert "topsecret" not in clean
    assert "[REDACTED]" in clean


def test_email_and_aws_key_are_redacted():
    clean, count = sanitize_text("contact dev@example.com with AKIAABCDEFGHIJKLMNOP")
    assert count == 2
    assert "dev@example.com" not in clean
    assert "AKIAABCDEFGHIJKLMNOP" not in clean


def test_clean_text_is_not_changed():
    clean, count = sanitize_text("Error: timeout exceeded when trying to connect from pg-pool")
    assert count == 0
    assert clean.startswith("Error: timeout exceeded")


def test_long_text_is_truncated_with_marker():
    clean, _ = sanitize_text("a" * 100, max_chars=20)
    assert clean.startswith("a" * 20)
    assert clean.endswith("...[truncated]")


def test_sanitize_incident_redacts_logs_but_keeps_structure():
    incident = dict(SAMPLE_INCIDENT)
    incident["error_logs"] = "FATAL password=topsecret\nError: pool timeout hsk_abcdef1234567890"
    clean, count = sanitize_incident(incident)
    assert count == 2
    assert "topsecret" not in clean["error_logs"]
    assert "hsk_abcdef" not in clean["error_logs"]
    assert clean["service"] == "payments-api"
    assert "pool timeout" in clean["error_logs"]


def test_error_signature_picks_error_lines():
    logs = "booting server\nlistening on 8080\nError: ECONNREFUSED redis:6379\nhealth ok"
    signature = error_signature(logs)
    assert "ECONNREFUSED" in signature
    assert "booting server" not in signature
