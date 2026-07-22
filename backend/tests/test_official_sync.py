from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AdvertisingCampaign, CampaignDailyStat, SellerAccount, SyncJob
from app.services.wildberries.client import WBAPIError
from app.services.wildberries.contracts import (
    CampaignDetail,
    CampaignGroupsResponse,
    CampaignStatsResponse,
)
from app.services.wildberries.official_sync import run_official_sync


class FakeWBClient:
    def __init__(self, campaign_ids: list[int]) -> None:
        self.campaign_ids = campaign_ids
        self.failed: set[int] = set()
        self.empty: set[int] = set()
        self.revised_dates: set[date] = set()
        self.missing_fields = False
        self.statuses = {campaign_id: 9 for campaign_id in campaign_ids}

    async def campaign_groups(self) -> CampaignGroupsResponse:
        return CampaignGroupsResponse.model_validate(
            {
                "adverts": [
                    {
                        "type": 9,
                        "status": 9,
                        "count": len(self.campaign_ids),
                        "advert_list": [
                            {"advertId": item, "changeTime": "2026-07-01T00:00:00+03:00"}
                            for item in self.campaign_ids
                        ],
                    }
                ],
                "all": len(self.campaign_ids),
            }
        )

    async def campaigns(
        self, *, ids: list[int] | None = None, statuses: list[int] | None = None
    ) -> list[CampaignDetail]:
        del statuses
        return [
            CampaignDetail.model_validate(
                {
                    "id": campaign_id,
                    "status": self.statuses[campaign_id],
                    "bid_type": "manual",
                    "settings": {"name": f"Campaign {campaign_id}", "payment_type": "cpm"},
                    "nm_settings": [{"nm_id": campaign_id + 100_000}],
                    "timestamps": {"updated": "2026-07-01T00:00:00+03:00"},
                }
            )
            for campaign_id in (ids or self.campaign_ids)
        ]

    async def campaign_stats(
        self, campaign_ids: list[int], date_from: date, date_to: date
    ) -> list[CampaignStatsResponse]:
        campaign_id = campaign_ids[0]
        if campaign_id in self.failed:
            raise WBAPIError("simulated campaign failure", status_code=503)
        if campaign_id in self.empty:
            return []
        days = []
        cursor = date_from
        while cursor <= date_to:
            spend = "12.50" if cursor not in self.revised_dates else "14.00"
            nm_stat = {
                "nmId": campaign_id + 100_000,
                "name": f"Product {campaign_id}",
                "clicks": 5,
                "sum": spend,
                "atbs": 2,
            }
            if not self.missing_fields:
                nm_stat.update({"views": 100, "orders": 1, "sum_price": "120.00"})
            days.append({"date": cursor, "apps": [{"appType": 1, "nms": [nm_stat]}]})
            cursor += timedelta(days=1)
        return [CampaignStatsResponse.model_validate({"advertId": campaign_id, "days": days})]


def _account_and_job(db: Session) -> tuple[SellerAccount, SyncJob]:
    account = SellerAccount(
        display_name="Integration account",
        token_reference="encrypted-placeholder",
        token_masked="test••••oken",
        token_category="promotion",
    )
    job = SyncJob(job_type="official_test", status="running", started_at=datetime.now(UTC))
    db.add_all([account, job])
    db.commit()
    return account, job


def _new_job(db: Session) -> SyncJob:
    job = SyncJob(job_type="official_test", status="running", started_at=datetime.now(UTC))
    db.add(job)
    db.commit()
    return job


@pytest.mark.asyncio
async def test_incremental_sync_is_idempotent_expands_and_revises(db: Session) -> None:
    account, job = _account_and_job(db)
    client = FakeWBClient([71_001])
    start, end = date(2026, 7, 1), date(2026, 7, 7)

    first = await run_official_sync(db, account, job, client, start, end)
    assert (first.status, first.inserted, first.updated) == ("success", 7, 0)
    assert db.scalar(select(func.count(CampaignDailyStat.id))) == 120 + 7
    assert account.last_successful_cursor == end

    second = await run_official_sync(db, account, _new_job(db), client, start, end)
    assert (second.inserted, second.updated, second.unchanged) == (0, 0, 7)
    assert db.scalar(select(func.count(CampaignDailyStat.id))) == 127

    client.revised_dates.add(date(2026, 7, 4))
    revised = await run_official_sync(db, account, _new_job(db), client, start, end)
    assert (revised.updated, revised.unchanged) == (1, 6)
    changed = db.scalar(
        select(CampaignDailyStat).where(
            CampaignDailyStat.stat_date == date(2026, 7, 4),
            CampaignDailyStat.spend == Decimal("14.00"),
        )
    )
    assert changed is not None and changed.data_revision == 2 and changed.payload_hash

    expanded_end = date(2026, 7, 30)
    expanded = await run_official_sync(db, account, _new_job(db), client, start, expanded_end)
    assert expanded.inserted == 23
    assert db.scalar(select(func.count(CampaignDailyStat.id))) == 150


@pytest.mark.asyncio
async def test_empty_missing_and_partial_failure_do_not_destroy_good_data(db: Session) -> None:
    account, job = _account_and_job(db)
    client = FakeWBClient([72_001, 72_002])
    client.failed.add(72_002)
    client.missing_fields = True
    day = date(2026, 7, 21)

    partial = await run_official_sync(db, account, job, client, day, day)
    assert partial.status == "partial_success"
    assert partial.failed_campaigns == [72_002]
    assert account.last_successful_cursor is None
    row = db.scalar(
        select(CampaignDailyStat)
        .join(AdvertisingCampaign)
        .where(AdvertisingCampaign.external_campaign_id == 72_001)
    )
    assert row is not None
    assert row.impressions is None and row.orders is None and row.spend == Decimal("12.50")

    client.failed.clear()
    client.empty.add(72_002)
    retry = await run_official_sync(
        db, account, _new_job(db), client, day, day, campaign_ids=[72_002]
    )
    assert retry.status == "success" and retry.empty_campaigns == [72_002]
    assert account.last_successful_cursor == day

    client.empty.clear()
    client.statuses[72_002] = 11
    status_update = await run_official_sync(
        db, account, _new_job(db), client, day, day, campaign_ids=[72_002]
    )
    assert status_update.inserted == 1
    campaign = db.scalar(
        select(AdvertisingCampaign).where(AdvertisingCampaign.external_campaign_id == 72_002)
    )
    assert campaign is not None and campaign.status == "paused"
