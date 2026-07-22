from __future__ import annotations

import argparse
import os
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path


def _docker() -> str:
    executable = shutil.which("docker")
    if not executable:
        raise SystemExit("Docker CLI is not available")
    return executable


def main() -> int:
    parser = argparse.ArgumentParser(description="Backup/restore the Compose PostgreSQL database")
    parser.add_argument("action", choices=["backup", "restore"])
    parser.add_argument("--compose-file", type=Path, default=Path("../docker-compose.yml"))
    parser.add_argument("--output-dir", type=Path, default=Path("../backups"))
    parser.add_argument("--backup-file", type=Path)
    args = parser.parse_args()
    base = [_docker(), "compose", "-f", str(args.compose_file.resolve())]
    user = os.getenv("POSTGRES_USER", "wb")
    database = os.getenv("POSTGRES_DB", "wb_ad_intelligence")
    if args.action == "backup":
        directory = args.output_dir.resolve()
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        target = directory / f"wb-ad-intelligence-{stamp}.dump"
        with target.open("wb") as output:
            result = subprocess.run(
                [*base, "exec", "-T", "db", "pg_dump", "-Fc", "-U", user, "-d", database],
                stdout=output,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        if result.returncode:
            target.unlink(missing_ok=True)
            raise SystemExit("PostgreSQL backup failed; inspect container logs")
        print(f"Backup: {target}")
        return 0
    if os.getenv("CONFIRM_RESTORE") != "YES":
        raise SystemExit("Restore refused; set CONFIRM_RESTORE=YES after verifying the target")
    if args.backup_file is None or not args.backup_file.is_file():
        raise SystemExit("Restore requires an existing --backup-file")
    with args.backup_file.resolve().open("rb") as source:
        result = subprocess.run(
            [
                *base,
                "exec",
                "-T",
                "db",
                "pg_restore",
                "--clean",
                "--if-exists",
                "-U",
                user,
                "-d",
                database,
            ],
            stdin=source,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    if result.returncode:
        raise SystemExit("PostgreSQL restore failed; inspect container logs")
    print("Restore completed; run migrations and health checks next")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
