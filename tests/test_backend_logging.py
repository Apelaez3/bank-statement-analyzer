from bank_analyzer_backend.logging import redact_sensitive


def test_redacts_sensitive_log_values() -> None:
    message = "account number=123456789 password=supersecret token=abc"

    redacted = redact_sensitive(message)

    assert "123456789" not in redacted
    assert "supersecret" not in redacted
    assert "abc" not in redacted
    assert "[REDACTED]" in redacted
