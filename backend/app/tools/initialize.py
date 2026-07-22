from __future__ import annotations

import sys
import time
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from app.core.config import get_settings
from app.db.session import SessionLocal, engine
from app.services.demo import seed_demo

MIGRATION_LOCK_ID = 811_204_726
DB_CONNECT_ATTEMPTS = 90
DB_CONNECT_DELAY_SECONDS = 2.0


def _upgrade() -> None:
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    command.upgrade(config, "head")


def _connect_with_retry():
    for attempt in range(1, DB_CONNECT_ATTEMPTS + 1):
        try:
            return engine.connect()
        except OperationalError:
            if attempt == DB_CONNECT_ATTEMPTS:
                raise
            print(
                f"Database connection not ready; retrying ({attempt}/{DB_CONNECT_ATTEMPTS})",
                file=sys.stderr,
            )
            time.sleep(DB_CONNECT_DELAY_SECONDS)
    raise RuntimeError("Database connection retry loop ended unexpectedly")


def initialize() -> int:
    settings = get_settings()
    database = make_url(settings.database_url)
    if database.drivername.startswith("sqlite") and database.database not in {None, ":memory:"}:
        Path(database.database).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    if engine.dialect.name == "postgresql":
        with _connect_with_retry() as connection:
            connection.execute(
                text("SELECT pg_advisory_lock(:lock_id)"), {"lock_id": MIGRATION_LOCK_ID}
            )
            try:
                _upgrade()
            finally:
                connection.execute(
                    text("SELECT pg_advisory_unlock(:lock_id)"), {"lock_id": MIGRATION_LOCK_ID}
                )
    else:
        _upgrade()
    if not settings.demo_mode:
        return 0
    with SessionLocal() as db:
        return seed_demo(db)


if __name__ == "__main__":
    count = initialize()
    print(f"Initialization complete; demo_records_processed={count}")
