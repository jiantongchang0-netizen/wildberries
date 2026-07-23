from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.main import app
from app.models import (
    CollectionJob,
    CompetitorMonitoringConfig,
    Product,
    ProductSnapshot,
    SearchPositionObservation,
)
from app.services.analytics.activity import activity_score
from app.services.competitor.collection import (
    ActiveCollectionJobError,
    create_collection_job,
    due_monitoring_configs,
    ensure_monitoring_config,
    execute_collection_job,
    next_collection_at,
)
from app.services.competitor.collectors import (
    FixturePublicCollector,
    PublicCollectionBlocked,
    PublicPageStructureChanged,
)


def competitor(db: Session) -> Product:
    product = db.scalar(select(Product).where(Product.ownership_type == "competitor").limit(1))
    assert product is not None
    return product


def test_default_monitoring_config_is_safe(db: Session) -> None:
    config = ensure_monitoring_config(db, competitor(db))

    assert config.enabled is False
    assert config.collection_frequency == "manual"
    assert config.keywords == []
    assert config.max_search_pages == 1
    assert config.collect_product_page is True
    assert config.next_collection_at is None


def test_collection_frequency_intervals() -> None:
    now = datetime(2026, 7, 22, tzinfo=UTC)

    assert next_collection_at("manual", now) is None
    assert next_collection_at("twice_daily", now) == now + timedelta(hours=12)
    assert next_collection_at("daily", now) == now + timedelta(days=1)
    assert next_collection_at("weekly", now) == now + timedelta(days=7)


def test_active_job_is_deduplicated(db: Session) -> None:
    product = competitor(db)
    first = create_collection_job(db, product.id)

    with pytest.raises(ActiveCollectionJobError) as caught:
        create_collection_job(db, product.id)

    assert caught.value.job_id == first.id


def test_due_configs_exclude_manual_paused_and_future(db: Session) -> None:
    product = competitor(db)
    config = ensure_monitoring_config(db, product)
    now = datetime.now(UTC)
    config.enabled = True
    config.collection_frequency = "daily"
    config.next_collection_at = now - timedelta(minutes=1)
    db.commit()

    assert [item.product_id for item in due_monitoring_configs(db, now=now)] == [product.id]

    config.auto_paused = True
    db.commit()
    assert due_monitoring_configs(db, now=now) == []


@pytest.mark.asyncio
async def test_fixture_job_persists_and_deduplicates_snapshots(db: Session, tmp_path: Path) -> None:
    product = competitor(db)
    config = ensure_monitoring_config(db, product)
    config.keywords = ["кофе"]
    config.save_evidence = True
    settings = Settings(
        _env_file=None,
        environment="testing",
        demo_mode=True,
        public_collection_enabled=True,
        competitor_evidence_dir=str(tmp_path),
    )
    factory = sessionmaker(bind=db.get_bind(), autoflush=False, expire_on_commit=False)
    before = db.scalar(
        select(func.count(ProductSnapshot.id)).where(ProductSnapshot.product_id == product.id)
    )
    first = create_collection_job(db, product.id)
    db.commit()

    await execute_collection_job(
        first.id, factory, collector=FixturePublicCollector(), settings=settings
    )
    db.expire_all()
    completed = db.get(CollectionJob, first.id)
    assert completed is not None
    assert completed.status == "success"
    assert completed.records_created == 2
    assert completed.evidence_path is not None
    assert (tmp_path / completed.evidence_path).is_file()
    after_first = db.scalar(
        select(func.count(ProductSnapshot.id)).where(ProductSnapshot.product_id == product.id)
    )
    assert after_first == before + 1

    second = create_collection_job(db, product.id)
    db.commit()
    await execute_collection_job(
        second.id, factory, collector=FixturePublicCollector(), settings=settings
    )
    db.expire_all()
    after_second = db.scalar(
        select(func.count(ProductSnapshot.id)).where(ProductSnapshot.product_id == product.id)
    )
    completed_second = db.get(CollectionJob, second.id)
    assert completed_second is not None
    assert after_second == after_first
    assert completed_second.records_updated == 1
    assert db.scalar(
        select(func.count(SearchPositionObservation.id)).where(
            SearchPositionObservation.product_id == product.id,
            SearchPositionObservation.keyword == "кофе",
        )
    )


class BlockedCollector(FixturePublicCollector):
    async def collect_product(self, nm_id: int, *, region: str, save_evidence: bool = False):  # type: ignore[no-untyped-def]
        raise PublicCollectionBlocked("captcha", code="captcha", evidence={"marker": "captcha"})


@pytest.mark.asyncio
async def test_blocked_job_records_evidence_and_auto_pauses(db: Session, tmp_path: Path) -> None:
    product = competitor(db)
    config = ensure_monitoring_config(db, product)
    config.enabled = True
    config.collection_frequency = "daily"
    config.next_collection_at = datetime.now(UTC)
    settings = Settings(
        _env_file=None,
        environment="testing",
        demo_mode=True,
        public_collection_enabled=True,
        competitor_failure_pause_threshold=1,
        competitor_evidence_dir=str(tmp_path),
    )
    factory = sessionmaker(bind=db.get_bind(), autoflush=False, expire_on_commit=False)
    job = create_collection_job(db, product.id)
    db.commit()

    await execute_collection_job(job.id, factory, collector=BlockedCollector(), settings=settings)
    db.expire_all()

    completed = db.get(CollectionJob, job.id)
    refreshed_config = db.get(CompetitorMonitoringConfig, config.id)
    assert completed is not None and refreshed_config is not None
    assert completed.status == "blocked"
    assert completed.error_code == "captcha"
    assert completed.evidence_path is not None
    assert refreshed_config.auto_paused is True
    assert refreshed_config.next_collection_at is None


def test_activity_requires_samples_and_two_timepoints() -> None:
    now = datetime.now(UTC)
    common = {
        "sponsored_rate": 1,
        "keyword_coverage": 1,
        "position_stability": 1,
        "time_coverage": 1,
        "ranking_signal": 1,
        "price_signal": 1,
        "content_signal": 1,
        "first_observed_at": now,
        "last_observed_at": now,
    }

    too_few = activity_score(samples=2, distinct_timepoints=2, **common)
    one_time = activity_score(samples=3, distinct_timepoints=1, **common)
    ready = activity_score(samples=3, distinct_timepoints=2, **common)

    assert too_few["score"] is None
    assert "样本不足" in str(too_few["explanation"])
    assert one_time["score"] is None
    assert "时间覆盖不足" in str(one_time["explanation"])
    assert ready["score"] == 100


def test_api_keeps_manual_collection_disabled(
    client: TestClient, auth_headers: dict[str, str], db: Session
) -> None:
    product = competitor(db)

    response = client.post(f"/api/v1/competitors/{product.id}/collect", headers=auth_headers)

    assert response.status_code == 403
    assert response.json()["message"] == "公开采集未启用"


def test_api_updates_config_and_returns_collection_status(
    client: TestClient, auth_headers: dict[str, str], db: Session
) -> None:
    product = competitor(db)

    updated = client.patch(
        f"/api/v1/competitors/{product.id}/monitoring-config",
        headers=auth_headers,
        json={
            "enabled": True,
            "region": " Санкт-Петербург ",
            "keywords": ["кофе", " КОФЕ ", "чай"],
            "collection_frequency": "twice_daily",
            "max_search_pages": 2,
        },
    )
    status_response = client.get(
        f"/api/v1/competitors/{product.id}/collection-status", headers=auth_headers
    )

    assert updated.status_code == 200
    assert updated.json()["region"] == "Санкт-Петербург"
    assert updated.json()["keywords"] == ["кофе", "чай"]
    assert updated.json()["next_collection_at"] is not None
    assert status_response.status_code == 200
    assert status_response.json()["public_collection_enabled"] is False
    assert status_response.json()["activity"]["distinct_timepoints"] >= 2


def test_enabled_demo_api_completes_fixture_job(
    client: TestClient, auth_headers: dict[str, str], db: Session, tmp_path: Path
) -> None:
    product = competitor(db)
    settings = Settings(
        _env_file=None,
        environment="testing",
        demo_mode=True,
        public_collection_enabled=True,
        competitor_evidence_dir=str(tmp_path),
    )
    app.dependency_overrides[get_settings] = lambda: settings

    queued = client.post(f"/api/v1/competitors/{product.id}/collect", headers=auth_headers)

    assert queued.status_code == 202
    job_id = queued.json()["job_id"]
    result = client.get(f"/api/v1/collection-jobs/{job_id}", headers=auth_headers)
    assert result.status_code == 200
    assert result.json()["status"] == "success"


@pytest.mark.asyncio
async def test_fixture_search_is_deterministic() -> None:
    collector = FixturePublicCollector()

    first = await collector.collect_search(123456, keyword="кофе", region="Москва", max_pages=2)
    second = await collector.collect_search(123456, keyword="кофе", region="Москва", max_pages=2)

    assert first.organic_position == second.organic_position
    assert first.page_number in (1, 2)
    assert first.evidence["source"] == "demo"


def test_api_rejects_more_than_twenty_keywords(
    client: TestClient, auth_headers: dict[str, str], db: Session
) -> None:
    product = competitor(db)

    response = client.patch(
        f"/api/v1/competitors/{product.id}/monitoring-config",
        headers=auth_headers,
        json={"keywords": [f"keyword-{index}" for index in range(21)]},
    )

    assert response.status_code == 422


def test_monitoring_api_rejects_owned_product(
    client: TestClient, auth_headers: dict[str, str], db: Session
) -> None:
    product = db.scalar(select(Product).where(Product.ownership_type == "own").limit(1))
    assert product is not None

    response = client.get(
        f"/api/v1/competitors/{product.id}/collection-status", headers=auth_headers
    )

    assert response.status_code == 404


def test_api_rejects_duplicate_active_job(
    client: TestClient, auth_headers: dict[str, str], db: Session, tmp_path: Path
) -> None:
    product = competitor(db)
    existing = create_collection_job(db, product.id)
    db.commit()
    settings = Settings(
        _env_file=None,
        environment="testing",
        demo_mode=True,
        public_collection_enabled=True,
        competitor_evidence_dir=str(tmp_path),
    )
    app.dependency_overrides[get_settings] = lambda: settings

    response = client.post(f"/api/v1/competitors/{product.id}/collect", headers=auth_headers)

    assert response.status_code == 409
    assert f"#{existing.id}" in response.json()["message"]


@pytest.mark.asyncio
async def test_job_fails_when_no_collection_target_is_enabled(db: Session, tmp_path: Path) -> None:
    product = competitor(db)
    config = ensure_monitoring_config(db, product)
    config.collect_product_page = False
    config.collect_search_position = False
    job = create_collection_job(db, product.id)
    db.commit()
    factory = sessionmaker(bind=db.get_bind(), autoflush=False, expire_on_commit=False)
    settings = Settings(
        _env_file=None,
        environment="testing",
        demo_mode=True,
        public_collection_enabled=True,
        competitor_evidence_dir=str(tmp_path),
    )

    await execute_collection_job(job.id, factory, settings=settings)
    db.expire_all()

    completed = db.get(CollectionJob, job.id)
    assert completed is not None
    assert completed.status == "failed"
    assert completed.error_code == "no_collection_targets"


class PageChangedCollector(FixturePublicCollector):
    async def collect_product(self, nm_id: int, *, region: str, save_evidence: bool = False):  # type: ignore[no-untyped-def]
        raise PublicPageStructureChanged("missing semantic fields")


@pytest.mark.asyncio
async def test_page_change_has_stable_failure_code(db: Session, tmp_path: Path) -> None:
    product = competitor(db)
    ensure_monitoring_config(db, product)
    job = create_collection_job(db, product.id)
    db.commit()
    factory = sessionmaker(bind=db.get_bind(), autoflush=False, expire_on_commit=False)
    settings = Settings(
        _env_file=None,
        environment="testing",
        demo_mode=True,
        public_collection_enabled=True,
        competitor_evidence_dir=str(tmp_path),
    )

    await execute_collection_job(
        job.id, factory, collector=PageChangedCollector(), settings=settings
    )
    db.expire_all()

    completed = db.get(CollectionJob, job.id)
    assert completed is not None
    assert completed.status == "failed"
    assert completed.error_code == "page_changed"
    assert completed.error_message == "页面结构发生变化，未找到预期公开字段。"


class SearchPageChangedCollector(FixturePublicCollector):
    async def collect_search(
        self,
        nm_id: int,
        *,
        keyword: str,
        region: str,
        max_pages: int,
        save_evidence: bool = False,
    ):  # type: ignore[no-untyped-def]
        raise PublicPageStructureChanged("search card changed")


@pytest.mark.asyncio
async def test_job_can_finish_with_partial_success(db: Session, tmp_path: Path) -> None:
    product = competitor(db)
    config = ensure_monitoring_config(db, product)
    config.keywords = ["кофе"]
    job = create_collection_job(db, product.id)
    db.commit()
    factory = sessionmaker(bind=db.get_bind(), autoflush=False, expire_on_commit=False)
    settings = Settings(
        _env_file=None,
        environment="testing",
        demo_mode=True,
        public_collection_enabled=True,
        competitor_evidence_dir=str(tmp_path),
    )

    await execute_collection_job(
        job.id, factory, collector=SearchPageChangedCollector(), settings=settings
    )
    db.expire_all()

    completed = db.get(CollectionJob, job.id)
    assert completed is not None
    assert completed.status == "partial_success"
    assert completed.error_code == "partial_failure"


@pytest.mark.asyncio
async def test_successful_scheduled_job_sets_next_run(db: Session, tmp_path: Path) -> None:
    product = competitor(db)
    config = ensure_monitoring_config(db, product)
    config.enabled = True
    config.collection_frequency = "daily"
    config.next_collection_at = datetime.now(UTC) - timedelta(minutes=1)
    job = create_collection_job(db, product.id, job_type="scheduled")
    db.commit()
    factory = sessionmaker(bind=db.get_bind(), autoflush=False, expire_on_commit=False)
    settings = Settings(
        _env_file=None,
        environment="testing",
        demo_mode=True,
        public_collection_enabled=True,
        competitor_evidence_dir=str(tmp_path),
    )

    await execute_collection_job(job.id, factory, settings=settings)
    db.expire_all()

    refreshed = db.get(CompetitorMonitoringConfig, config.id)
    assert refreshed is not None
    assert refreshed.last_collected_at is not None
    assert refreshed.next_collection_at is not None
    assert refreshed.next_collection_at > refreshed.last_collected_at
