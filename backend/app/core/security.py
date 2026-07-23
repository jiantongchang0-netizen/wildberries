from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Annotated, Any

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings

bearer_scheme = HTTPBearer(auto_error=False)
SENSITIVE_KEYS = {
    "authorization",
    "token",
    "api_token",
    "access_token",
    "cookie",
    "set-cookie",
    "password",
    "secret",
    "device_token",
    "pairing_code",
}


@dataclass
class LoginAttemptStore:
    attempts: defaultdict[str, deque[float]]
    lock: threading.Lock


_login_attempts = LoginAttemptStore(defaultdict(deque), threading.Lock())
_browser_requests = LoginAttemptStore(defaultdict(deque), threading.Lock())


def mask_secret(value: str | None) -> str | None:
    if not value:
        return None
    if len(value) <= 8:
        return "•" * len(value)
    return f"{value[:4]}{'•' * 8}{value[-4:]}"


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: ("[REDACTED]" if key.lower() in SENSITIVE_KEYS else redact(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


def _fernet(settings: Settings) -> Fernet:
    if settings.token_encryption_key:
        raw = settings.token_encryption_key.encode()
        try:
            return Fernet(raw)
        except ValueError:
            pass
    digest = hashlib.sha256(settings.app_secret_key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def create_admin_session(settings: Settings | None = None) -> str:
    current = settings or get_settings()
    issued_at = int(time.time())
    payload = {
        "sub": current.admin_username,
        "iat": issued_at,
        "exp": issued_at + current.session_ttl_seconds,
        "nonce": secrets.token_urlsafe(12),
    }
    encoded = _b64encode(json.dumps(payload, separators=(",", ":")).encode())
    signature = hmac.new(current.app_secret_key.encode(), encoded.encode(), hashlib.sha256).digest()
    return f"{encoded}.{_b64encode(signature)}"


def verify_admin_session(token: str, settings: Settings | None = None) -> str | None:
    current = settings or get_settings()
    try:
        encoded, received_signature = token.split(".", 1)
        expected = hmac.new(
            current.app_secret_key.encode(), encoded.encode(), hashlib.sha256
        ).digest()
        if not hmac.compare_digest(expected, _b64decode(received_signature)):
            return None
        payload = json.loads(_b64decode(encoded))
        if payload.get("sub") != current.admin_username or int(payload.get("exp", 0)) < int(
            time.time()
        ):
            return None
        return current.admin_username
    except (ValueError, TypeError, json.JSONDecodeError):
        return None


def check_login_rate_limit(client_id: str, settings: Settings) -> None:
    now = time.monotonic()
    with _login_attempts.lock:
        attempts = _login_attempts.attempts[client_id]
        cutoff = now - settings.login_rate_limit_window_seconds
        while attempts and attempts[0] < cutoff:
            attempts.popleft()
        if len(attempts) >= settings.login_rate_limit_attempts:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="登录尝试过多，请稍后重试",
                headers={"Retry-After": str(settings.login_rate_limit_window_seconds)},
            )


def record_login_failure(client_id: str) -> None:
    with _login_attempts.lock:
        _login_attempts.attempts[client_id].append(time.monotonic())


def clear_login_failures(client_id: str) -> None:
    with _login_attempts.lock:
        _login_attempts.attempts.pop(client_id, None)


def check_browser_rate_limit(
    key: str,
    settings: Settings,
    *,
    limit: int | None = None,
) -> None:
    now = time.monotonic()
    window = 60
    maximum = limit or settings.browser_observation_rate_limit_per_minute
    with _browser_requests.lock:
        attempts = _browser_requests.attempts[key]
        cutoff = now - window
        while attempts and attempts[0] < cutoff:
            attempts.popleft()
        if len(attempts) >= maximum:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="浏览器观察请求过多，请稍后重试",
                headers={"Retry-After": str(window)},
            )
        attempts.append(now)


def encrypt_token(token: str, settings: Settings | None = None) -> str:
    return _fernet(settings or get_settings()).encrypt(token.encode()).decode()


def decrypt_token(ciphertext: str, settings: Settings | None = None) -> str:
    try:
        return _fernet(settings or get_settings()).decrypt(ciphertext.encode()).decode()
    except InvalidToken as exc:
        raise ValueError("Token reference cannot be decrypted with the configured key") from exc


def require_admin(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> str:
    username = (
        verify_admin_session(credentials.credentials, settings) if credentials is not None else None
    )
    if not username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="管理员身份验证失败",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return username
