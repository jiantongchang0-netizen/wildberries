from __future__ import annotations

import asyncio
import hashlib
import json
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from statistics import mean
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import (
    CollectionJob,
    CompetitorMonitoringConfig,
    Product,
    ProductSnapshot,
    SearchPositionObservation,
)
from app.services.analytics.activity import activity_score
from app.services.competitor.collectors import (
    FixturePublicCollector,
    PlaywrightPublicCollector,
    PublicCollectionBlocked,
    PublicCollector,
    PublicPageNotFound,
    PublicPageStructureChanged,
    PublicProductData,
)

ACTIVE_JOB_STATUSES = ("queued", "running")
VALID_OBSERVATION_STATUSES = ("success",)
_COLLECTION_GATE = threading.BoundedSemaphore(1)


class ActiveCollectionJobError(RuntimeError):
    def __init__(self, job_id: int) -> None:
        super().__init__(f"Collection job {job_id} is already active")
        self.job_id = job_id


def ensure_monitoring_config(
    db: Session, product: Product, *, settings: Settings | None = None
) -> CompetitorMonitoringConfig:
    config = db.scalar(
        select(CompetitorMonitoringConfig).where(
            CompetitorMonitoringConfig.product_id == product.id
        )
    )
    if config is None:
        active_settings = settings or get_settings()
        config = CompetitorMonitoringConfig(
            product_id=product.id,
            region="Москва",
            keywords=[],
            max_search_pages=min(1, active_settings.competitor_max_search_pages),
        )
        db.add(config)
        db.flush()
    return config


def next_collection_at(frequency: str, now: datetime) -> datetime | None:
    intervals = {
        "twice_daily": timedelta(hours=12),
        "daily": timedelta(days=1),
        "weekly": timedelta(days=7),
    }
    interval = intervals.get(frequency)
    return now + interval if interval else None


def create_collection_job(
    db: Session, product_id: int, *, job_type: str = "manual"
) -> CollectionJob:
    active = db.scalar(
        select(CollectionJob)
        .where(
            CollectionJob.product_id == product_id,
            CollectionJob.status.in_(ACTIVE_JOB_STATUSES),
        )
        .order_by(CollectionJob.created_at.desc())
        .limit(1)
    )
    if active is not None:
        raise ActiveCollectionJobError(active.id)
    job = CollectionJob(product_id=product_id, job_type=job_type, status="queued")
    db.add(job)
    db.flush()
    return job


def due_monitoring_configs(
    db: Session, *, now: datetime | None = None, limit: int = 50
) -> list[CompetitorMonitoringConfig]:
    current = now or datetime.now(UTC)
    return list(
        db.scalars(
            select(CompetitorMonitoringConfig)
            .where(
                CompetitorMonitoringConfig.enabled.is_(True),
                CompetitorMonitoringConfig.auto_paused.is_(False),
                CompetitorMonitoringConfig.collection_frequency != "manual",
                CompetitorMonitoringConfig.next_collection_at.is_not(None),
                CompetitorMonitoringConfig.next_collection_at <= current,
            )
            .order_by(CompetitorMonitoringConfig.next_collection_at.asc())
            .limit(limit)
        ).all()
    )


def _json_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _product_payload(data: PublicProductData) -> dict[str, Any]:
    return {
        "nm_id": data.nm_id,
        "title": data.title,
        "brand": data.brand,
        "seller_name": data.seller_name,
        "current_price": data.current_price,
        "original_price": data.original_price,
        "discount_percent": data.discount_percent,
        "rating": data.rating,
        "review_count": data.review_count,
        "promotion_labels": data.promotion_labels,
        "availability_status": data.availability_status,
        "delivery_text": data.delivery_text,
        "image_url": data.image_url,
    }


def _persist_product_snapshot(
    db: Session, product: Product, data: PublicProductData
) -> tuple[int, int, dict[str, Any]]:
    payload = _product_payload(data)
    payload_hash = _json_hash(payload)
    existing = db.scalar(
        select(ProductSnapshot)
        .where(
            ProductSnapshot.product_id == product.id,
            ProductSnapshot.payload_hash == payload_hash,
        )
        .order_by(ProductSnapshot.observed_at.desc())
        .limit(1)
    )
    if existing is None:
        db.add(
            ProductSnapshot(
                product_id=product.id,
                observed_at=data.observed_at,
                price=data.current_price,
                original_price=data.original_price,
                discount_percent=data.discount_percent,
                rating=data.rating,
                review_count=data.review_count,
                availability_status=data.availability_status,
                delivery_text=data.delivery_text,
                promotion_labels=data.promotion_labels,
                raw_payload={"source": "public_observation", "evidence": data.evidence},
                collection_status="success",
                payload_hash=payload_hash,
                first_seen_at=data.observed_at,
                last_seen_at=data.observed_at,
            )
        )
        created, updated = 1, 0
    else:
        existing.last_seen_at = data.observed_at
        created, updated = 0, 1
    for field in (
        "title",
        "brand",
        "seller_name",
        "current_price",
        "original_price",
        "discount_percent",
        "rating",
        "review_count",
        "image_url",
    ):
        value = getattr(data, field)
        if value is not None:
            setattr(product, field, value)
    return created, updated, {"kind": "product", "payload_hash": payload_hash, **data.evidence}


def _evidence_directory(settings: Settings) -> Path:
    return Path(settings.competitor_evidence_dir).resolve()


def _cleanup_old_evidence(settings: Settings, now: datetime) -> None:
    directory = _evidence_directory(settings)
    if not directory.exists():
        return
    cutoff = now.timestamp() - settings.competitor_evidence_retention_days * 86_400
    for path in directory.iterdir():
        if path.is_file() and path.stat().st_mtime < cutoff:
            path.unlink(missing_ok=True)


def _write_evidence(
    settings: Settings, job_id: int, evidence: list[dict[str, Any]], now: datetime
) -> str:
    directory = _evidence_directory(settings)
    directory.mkdir(parents=True, exist_ok=True)
    _cleanup_old_evidence(settings, now)
    path = directory / f"collection-job-{job_id}.json"
    path.write_text(
        json.dumps(
            {"job_id": job_id, "recorded_at": now.isoformat(), "evidence": evidence},
            ensure_ascii=False,
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )
    return path.name


def _choose_collector(settings: Settings) -> PublicCollector:
    if settings.demo_mode:
        return FixturePublicCollector()
    return PlaywrightPublicCollector()


def _failure_code(exc: BaseException) -> tuple[str, str, str]:
    if isinstance(exc, PublicCollectionBlocked):
        return (
            "blocked",
            exc.code,
            "公开页面出现验证码或访问限制，已停止采集。",
        )
    if isinstance(exc, PublicPageNotFound):
        return "failed", "not_found", "公开商品或搜索页面不存在（HTTP 404）。"
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError)) or "Timeout" in type(exc).__name__:
        return "failed", "timeout", "公开页面请求超时，已停止本次采集。"
    if isinstance(exc, PublicPageStructureChanged):
        return "failed", "page_changed", "页面结构发生变化，未找到预期公开字段。"
    return "failed", "collector_error", "公开采集失败；请查看证据并稍后重试。"


async def _collect_targets(
    db: Session,
    product: Product,
    config: CompetitorMonitoringConfig,
    collector: PublicCollector,
    settings: Settings,
) -> tuple[int, int, int, list[dict[str, Any]], list[tuple[str, str]]]:
    created = 0
    updated = 0
    successful_targets = 0
    evidence: list[dict[str, Any]] = []
    errors: list[tuple[str, str]] = []
    if config.collect_product_page:
        try:
            data = await collector.collect_product(
                product.nm_id,
                region=config.region,
                save_evidence=config.save_evidence,
            )
            new_count, updated_count, item_evidence = _persist_product_snapshot(db, product, data)
            created += new_count
            updated += updated_count
            successful_targets += 1
            evidence.append(item_evidence)
        except PublicCollectionBlocked:
            raise
        except Exception as exc:
            _, code, message = _failure_code(exc)
            errors.append((code, message))
            failure_evidence: dict[str, Any] = {
                "kind": "product",
                "error_type": type(exc).__name__,
                "code": code,
            }
            if isinstance(exc, (PublicPageStructureChanged, PublicPageNotFound)):
                failure_evidence.update(exc.evidence)
            evidence.append(failure_evidence)

    if config.collect_search_position:
        for keyword in config.keywords:
            try:
                result = await collector.collect_search(
                    product.nm_id,
                    keyword=keyword,
                    region=config.region,
                    max_pages=min(config.max_search_pages, settings.competitor_max_search_pages),
                    save_evidence=config.save_evidence,
                )
                db.add(
                    SearchPositionObservation(
                        product_id=product.id,
                        keyword=keyword,
                        region=config.region,
                        observed_at=result.observed_at,
                        organic_position=result.organic_position,
                        page_number=result.page_number,
                        sponsored_detected=result.sponsored_detected,
                        sponsored_position=result.sponsored_position,
                        evidence=result.evidence,
                        collection_status=result.collection_status,
                        selector_version=str(result.evidence.get("selector_version") or "") or None,
                    )
                )
                created += 1
                successful_targets += 1
                evidence.append({"kind": "search", "keyword": keyword, **result.evidence})
            except PublicCollectionBlocked:
                raise
            except Exception as exc:
                _, code, message = _failure_code(exc)
                errors.append((code, f"{keyword}: {message}"))
                failure_evidence = {
                    "kind": "search",
                    "keyword": keyword,
                    "error_type": type(exc).__name__,
                    "code": code,
                }
                if isinstance(exc, (PublicPageStructureChanged, PublicPageNotFound)):
                    failure_evidence.update(exc.evidence)
                db.add(
                    SearchPositionObservation(
                        product_id=product.id,
                        keyword=keyword,
                        region=config.region,
                        observed_at=datetime.now(UTC),
                        organic_position=None,
                        page_number=None,
                        sponsored_detected=None,
                        sponsored_position=None,
                        evidence={"error_type": type(exc).__name__, "code": code},
                        collection_status="parsing_failed" if code == "page_changed" else "failed",
                        selector_version=getattr(collector, "selector_version", None),
                    )
                )
                created += 1
                evidence.append(failure_evidence)
    if not config.collect_product_page and not (config.collect_search_position and config.keywords):
        errors.append(("no_collection_targets", "未启用任何可执行的采集目标。"))
    return created, updated, successful_targets, evidence, errors


async def _execute_collection_job_unlocked(
    job_id: int,
    session_factory: Callable[[], Session],
    *,
    collector: PublicCollector | None = None,
    settings: Settings | None = None,
) -> None:
    active_settings = settings or get_settings()
    started_clock = time.perf_counter()
    with session_factory() as db:
        job = db.get(CollectionJob, job_id)
        if job is None or job.status != "queued":
            return
        product = db.get(Product, job.product_id)
        if product is None or product.ownership_type != "competitor":
            job.status = "failed"
            job.error_code = "competitor_not_found"
            job.error_message = "竞品不存在。"
            job.finished_at = datetime.now(UTC)
            db.commit()
            return
        config = ensure_monitoring_config(db, product, settings=active_settings)
        job.status = "running"
        job.started_at = datetime.now(UTC)
        job.attempts += 1
        selected_collector = collector or _choose_collector(active_settings)
        job.collector_version = getattr(
            selected_collector, "collector_version", type(selected_collector).__name__
        )
        job.selector_version = getattr(selected_collector, "selector_version", None)
        db.commit()

        evidence: list[dict[str, Any]] = []
        now = datetime.now(UTC)
        try:
            created, updated, successful_targets, evidence, errors = await asyncio.wait_for(
                _collect_targets(db, product, config, selected_collector, active_settings),
                timeout=active_settings.competitor_collection_timeout_seconds,
            )
            job.records_created = created
            job.records_updated = updated
            if errors and successful_targets:
                job.status = "partial_success"
                job.error_code = "partial_failure"
                job.error_message = "；".join(message for _, message in errors)[:1000]
            elif errors:
                job.status = "failed"
                job.error_code = errors[0][0]
                job.error_message = "；".join(message for _, message in errors)[:1000]
            else:
                job.status = "success"
            if job.status in ("success", "partial_success"):
                config.last_collected_at = now
                config.consecutive_failures = 0
                config.auto_paused = False
                config.next_collection_at = (
                    next_collection_at(config.collection_frequency, now) if config.enabled else None
                )
            else:
                config.consecutive_failures += 1
        except Exception as exc:
            job.status, job.error_code, job.error_message = _failure_code(exc)
            config.consecutive_failures += 1
            exception_evidence = {
                "kind": "failure",
                "error_type": type(exc).__name__,
                "code": job.error_code,
            }
            if isinstance(
                exc,
                (PublicCollectionBlocked, PublicPageStructureChanged, PublicPageNotFound),
            ):
                exception_evidence.update(exc.evidence)
            evidence.append(exception_evidence)

        if job.status in ("failed", "blocked"):
            if config.consecutive_failures >= active_settings.competitor_failure_pause_threshold:
                config.auto_paused = True
                config.next_collection_at = None
            elif config.enabled and config.collection_frequency != "manual":
                delay_hours = min(24, 2 ** min(config.consecutive_failures, 5))
                config.next_collection_at = now + timedelta(hours=delay_hours)
        if config.save_evidence or job.status in ("failed", "blocked", "partial_success"):
            try:
                job.evidence_path = _write_evidence(active_settings, job.id, evidence, now)
            except OSError:
                if job.status == "success":
                    job.status = "partial_success"
                    job.error_code = "evidence_write_failed"
                    job.error_message = "采集成功，但证据文件保存失败。"
                elif not job.error_message:
                    job.error_message = "证据文件保存失败。"
        job.finished_at = datetime.now(UTC)
        job.duration_ms = int((time.perf_counter() - started_clock) * 1000)
        db.commit()


async def execute_collection_job(
    job_id: int,
    session_factory: Callable[[], Session],
    *,
    collector: PublicCollector | None = None,
    settings: Settings | None = None,
) -> None:
    while not _COLLECTION_GATE.acquire(blocking=False):
        await asyncio.sleep(0.05)
    try:
        await _execute_collection_job_unlocked(
            job_id,
            session_factory,
            collector=collector,
            settings=settings,
        )
    finally:
        _COLLECTION_GATE.release()


def competitor_activity_data(db: Session, product_id: int) -> dict[str, object]:
    snapshots = list(
        db.scalars(
            select(ProductSnapshot)
            .where(
                ProductSnapshot.product_id == product_id,
                ProductSnapshot.collection_status.in_(VALID_OBSERVATION_STATUSES),
            )
            .order_by(ProductSnapshot.observed_at.asc())
        ).all()
    )
    rankings = list(
        db.scalars(
            select(SearchPositionObservation)
            .where(
                SearchPositionObservation.product_id == product_id,
                SearchPositionObservation.collection_status.in_(VALID_OBSERVATION_STATUSES),
            )
            .order_by(SearchPositionObservation.observed_at.asc())
        ).all()
    )
    timestamps = [row.observed_at for row in snapshots] + [row.observed_at for row in rankings]
    normalized_times = {
        value.replace(second=0, microsecond=0).isoformat()
        for value in timestamps
        if value is not None
    }
    positions = [row.organic_position for row in rankings if row.organic_position is not None]
    sponsored_count = sum(row.sponsored_detected is True for row in rankings)
    sponsored_rate = Decimal(sponsored_count) / Decimal(len(rankings)) if rankings else Decimal(0)
    keywords = {row.keyword.casefold() for row in rankings}
    if len(positions) >= 2:
        average_position = Decimal(str(mean(positions)))
        average_deviation = Decimal(
            str(mean(abs(value - float(average_position)) for value in positions))
        )
        position_stability = max(
            Decimal(0), Decimal(1) - average_deviation / max(average_position, Decimal(1))
        )
    else:
        position_stability = Decimal("0.5") if positions else Decimal(0)
    ranking_signal = (
        max(Decimal(0), Decimal(1) - Decimal(str(mean(positions))) / Decimal(300))
        if positions
        else Decimal(0)
    )
    prices = {row.price for row in snapshots if row.price is not None}
    reviews = [row.review_count for row in snapshots if row.review_count is not None]
    price_signal = min(Decimal(len(prices)) / Decimal(3), Decimal(1))
    content_signal = (
        Decimal(1) if len(set(reviews)) >= 2 else Decimal("0.3") if reviews else Decimal(0)
    )
    return activity_score(
        samples=len(timestamps),
        sponsored_rate=sponsored_rate,
        keyword_coverage=min(Decimal(len(keywords)) / Decimal(5), Decimal(1)),
        position_stability=position_stability,
        time_coverage=min(Decimal(len(normalized_times)) / Decimal(7), Decimal(1)),
        ranking_signal=ranking_signal,
        price_signal=price_signal,
        content_signal=content_signal,
        distinct_timepoints=len(normalized_times),
        first_observed_at=min(timestamps) if timestamps else None,
        last_observed_at=max(timestamps) if timestamps else None,
    )


def collected_field_count(snapshot: ProductSnapshot | None) -> int:
    if snapshot is None:
        return 0
    return sum(
        getattr(snapshot, field) not in (None, [], "")
        for field in (
            "price",
            "original_price",
            "discount_percent",
            "rating",
            "review_count",
            "availability_status",
            "delivery_text",
            "promotion_labels",
        )
    )
