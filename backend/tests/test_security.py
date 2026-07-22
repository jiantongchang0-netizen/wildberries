import pytest

from app.core.config import Settings
from app.core.security import (
    check_login_rate_limit,
    clear_login_failures,
    create_admin_session,
    decrypt_token,
    encrypt_token,
    mask_secret,
    record_login_failure,
    redact,
    verify_admin_session,
)


def test_token_encryption_and_masking() -> None:
    settings = Settings(app_secret_key="unit-test-key")
    token = "very-secret-wildberries-token"
    encrypted = encrypt_token(token, settings)
    assert token not in encrypted
    assert decrypt_token(encrypted, settings) == token
    assert mask_secret(token) == "very••••••••oken"


def test_recursive_redaction() -> None:
    payload = {"Authorization": "secret", "nested": {"token": "secret", "safe": 1}}
    assert redact(payload) == {
        "Authorization": "[REDACTED]",
        "nested": {"token": "[REDACTED]", "safe": 1},
    }


def test_signed_admin_session_and_non_demo_startup_guards() -> None:
    settings = Settings(app_secret_key="x" * 32, session_ttl_seconds=60)
    token = create_admin_session(settings)
    assert verify_admin_session(token, settings) == settings.admin_username
    assert verify_admin_session(token + "tampered", settings) is None

    unsafe = Settings(demo_mode=False)
    with pytest.raises(ValueError, match="Unsafe non-Demo configuration"):
        unsafe.validate_runtime_security()


def test_login_failure_rate_limit() -> None:
    settings = Settings(login_rate_limit_attempts=2, login_rate_limit_window_seconds=60)
    client_id = "unit-test-client"
    clear_login_failures(client_id)
    record_login_failure(client_id)
    record_login_failure(client_id)
    with pytest.raises(Exception) as exc:
        check_login_rate_limit(client_id, settings)
    assert getattr(exc.value, "status_code", None) == 429
    clear_login_failures(client_id)
