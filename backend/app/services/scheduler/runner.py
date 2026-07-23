from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

from apscheduler.schedulers.background import BackgroundScheduler

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import SyncJob
from app.services.competitor.collection import (
    ActiveCollectionJobError,
    create_collection_job,
    due_monitoring_configs,
    execute_collection_job,
)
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


def scheduled_competitor_collection() -> None:
    settings = get_settings()
    if not settings.public_collection_enabled:
        return
    job_ids: list[int] = []
    with SessionLocal() as db:
        for config in due_monitoring_configs(db):
            try:
                job = create_collection_job(db, config.product_id, job_type="scheduled")
            except ActiveCollectionJobError:
                continue
            job_ids.append(job.id)
        db.commit()
    for job_id in job_ids:
        try:
            asyncio.run(execute_collection_job(job_id, SessionLocal, settings=settings))
        except Exception as exc:  # pragma: no cover - operational safeguard
            logger.exception(
                "scheduled_competitor_collection_failed",
                extra={"job_id": job_id, "error_type": type(exc).__name__},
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
    if settings.public_collection_enabled:
        scheduler.add_job(
            scheduled_competitor_collection,
            "interval",
            minutes=1,
            id="competitor-public-collection",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
    return scheduler
