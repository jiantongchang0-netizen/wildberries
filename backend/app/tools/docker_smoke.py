from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path


def _request(url: str, *, data: dict[str, str] | None = None, token: str = "") -> bytes:
    payload = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(
        urllib.request.Request(url, data=payload, headers=headers), timeout=10
    ) as response:
        return response.read()


def _wait(url: str, seconds: int = 180) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            _request(url)
            return
        except (OSError, urllib.error.URLError):
            time.sleep(2)
    raise RuntimeError(f"Health check timed out: {url}")


def main() -> int:
    docker = shutil.which("docker")
    if not docker:
        raise SystemExit("Docker CLI is not available; smoke test was not run")
    compose_file = Path(__file__).resolve().parents[3] / "docker-compose.yml"
    project = f"wb-beta-smoke-{os.getpid()}"
    if not project.startswith("wb-beta-smoke-"):
        raise SystemExit("Unsafe Compose project name")
    env = {
        **os.environ,
        "BACKEND_PORT": "18000",
        "FRONTEND_PORT": "13000",
        "DEMO_MODE": "true",
        "ADMIN_USERNAME": "admin",
        "ADMIN_PASSWORD": "demo-admin",
    }
    base = [docker, "compose", "-f", str(compose_file), "-p", project]

    def run(*args: str) -> None:
        print("RUN docker compose " + " ".join(args))
        subprocess.run([*base, *args], env=env, check=True)

    try:
        run("config", "--quiet")
        run("build")
        run("up", "-d")
        _wait("http://localhost:18000/api/v1/system/health")
        _wait("http://localhost:13000")
        _wait("http://localhost:13000/backend-api/system/health")
        api_base = "http://localhost:13000/backend-api"
        login = json.loads(
            _request(
                f"{api_base}/auth/login",
                data={"username": "admin", "password": "demo-admin"},
            )
        )
        token = login["access_token"]
        before = json.loads(_request(f"{api_base}/stats/dashboard", token=token))
        if len(_request(f"{api_base}/exports/excel", token=token)) < 1000:
            raise RuntimeError("Excel export was unexpectedly small")
        if b"campaign_id" not in _request(f"{api_base}/exports/csv", token=token):
            raise RuntimeError("CSV export contract failed")
        run("restart")
        _wait("http://localhost:18000/api/v1/system/health")
        _wait("http://localhost:13000/backend-api/system/health")
        login = json.loads(
            _request(
                f"{api_base}/auth/login",
                data={"username": "admin", "password": "demo-admin"},
            )
        )
        after = json.loads(
            _request(
                f"{api_base}/stats/dashboard",
                token=login["access_token"],
            )
        )
        if before["products_count"] != after["products_count"]:
            raise RuntimeError("Data persistence check failed after restart")
        run("stop")
        run("start")
        _wait("http://localhost:18000/api/v1/system/health")
        _wait("http://localhost:13000/backend-api/system/health")
        print("Docker smoke passed: clean volume, health, proxy, exports, restart and persistence")
        return 0
    finally:
        subprocess.run([*base, "down", "--volumes"], env=env, check=False)


if __name__ == "__main__":
    raise SystemExit(main())
