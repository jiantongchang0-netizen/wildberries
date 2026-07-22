from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
from pathlib import Path

import httpx
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import engine


def _status(name: str, state: str, detail: str) -> None:
    print(f"[{state.upper():4}] {name}: {detail}")


def _http_check(name: str, url: str) -> bool:
    try:
        response = httpx.get(url, timeout=3, follow_redirects=False)
        healthy = response.status_code < 400
        _status(name, "ok" if healthy else "fail", f"HTTP {response.status_code}")
        return healthy
    except httpx.HTTPError:
        _status(name, "warn", "not reachable")
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Safe local environment diagnostics")
    parser.add_argument("--no-http", action="store_true", help="Skip running service probes")
    args = parser.parse_args()
    failures = 0
    _status("Python", "ok", platform.python_version())
    node = shutil.which("node")
    if node:
        version = subprocess.run(
            [node, "--version"], capture_output=True, text=True, check=False
        ).stdout.strip()
        _status("Node", "ok", version or "available")
    else:
        _status("Node", "fail", "not found in PATH")
        failures += 1
    try:
        settings = get_settings()
        _status("Environment mode", "ok", "demo" if settings.demo_mode else "non-demo")
        configured = [
            name
            for name in (
                "DATABASE_URL",
                "APP_SECRET_KEY",
                "TOKEN_ENCRYPTION_KEY",
                "ADMIN_PASSWORD",
                "WB_PROMOTION_API_TOKEN",
                "WB_ANALYTICS_API_TOKEN",
                "WB_API_TOKEN",
            )
            if os.getenv(name)
        ]
        _status(
            "Environment variables",
            "ok",
            "configured names: " + (", ".join(configured) if configured else "none; defaults used"),
        )
        key_state = "valid Fernet key" if settings.token_encryption_key else "Demo-derived key"
        _status("Token encryption", "ok" if settings.token_encryption_key else "warn", key_state)
    except ValueError as exc:
        _status("Security configuration", "fail", str(exc))
        return 1
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            current = connection.scalar(text("SELECT version_num FROM alembic_version"))
        config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
        expected = ScriptDirectory.from_config(config).get_current_head()
        migration_ok = current == expected
        _status(
            "Database/migration",
            "ok" if migration_ok else "fail",
            f"reachable; current={current or 'none'}, expected={expected}",
        )
        failures += 0 if migration_ok else 1
    except Exception as exc:
        _status("Database/migration", "fail", f"{type(exc).__name__}; no credentials shown")
        failures += 1
    if not args.no_http:
        _http_check(
            "Backend health",
            os.getenv("BACKEND_HEALTH_URL", "http://localhost:8000/api/v1/system/health"),
        )
        _http_check("Frontend health", os.getenv("FRONTEND_HEALTH_URL", "http://localhost:3000"))
    _status(
        "WB credentials",
        "ok"
        if any(
            (
                settings.wb_promotion_api_token,
                settings.wb_analytics_api_token,
                settings.wb_api_token,
            )
        )
        else "warn",
        "configured"
        if any(
            (
                settings.wb_promotion_api_token,
                settings.wb_analytics_api_token,
                settings.wb_api_token,
            )
        )
        else "not configured",
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
