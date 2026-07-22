from __future__ import annotations

import logging
from datetime import UTC, datetime

from apscheduler.schedulers.background import BackgroundScheduler

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import SyncJob
from app.services.demo import seed_demo

logger = logging.getLogger("scheduler")


def scheduled_demo_refresh() -> None:
    with SessionLocal() as db:
        try:
            count = seed_demo(db)
            now = datetime.now(UTC)
            db.add(
                SyncJob(
                    job_type="demo_scheduled",
                    status="success",
                    started_at=now,
                    finished_at=now,
                    records_processed=count,
                    duration_ms=0,
                )
            )
            db.commit()
        except Exception as exc:  # pragma: no cover - operational safeguard
            db.rollback()
            logger.exception(
                "scheduled_demo_refresh_failed", extra={"error_type": type(exc).__name__}
            )


def create_scheduler() -> BackgroundScheduler:
    settings = get_settings()
    scheduler = BackgroundScheduler(timezone=settings.default_timezone)
    if settings.demo_mode:
        scheduler.add_job(
            scheduled_demo_refresh,
            "interval",
            hours=6,
            id="demo-refresh",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
    return scheduler
