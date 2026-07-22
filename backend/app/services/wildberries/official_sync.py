from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AdvertisingCampaign,
    CampaignDailyStat,
    CampaignProduct,
    Product,
    SellerAccount,
    SyncJob,
)
from app.services.analytics.metrics import RawMetrics, calculate_metrics
from app.services.wildberries.client import WBAPIError, WildberriesClient
from app.services.wildberries.contract_capture import schema_fingerprint
from app.services.wildberries.contracts import CampaignDetail, CampaignStatsResponse, NMStat
from app.services.wildberries.sync import slice_date_range

CAMPAIGN_STATUS = {
    -1: "deleted",
    4: "ready",
    7: "completed",
    8: "declined",
    9: "active",
    11: "paused",
}
STAT_ELIGIBLE_STATUSES = {7, 9, 11}


@dataclass
class OfficialSyncResult:
    status: str
    processed: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    failed_campaigns: list[int] = field(default_factory=list)
    empty_campaigns: list[int] = field(default_factory=list)
    skipped_campaigns: list[int] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)

    def details(self, date_from: date, date_to: date) -> dict[str, Any]:
        return {
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
            "inserted": self.inserted,
            "updated": self.updated,
            "unchanged": self.unchanged,
            "failed_campaign_ids": self.failed_campaigns,
            "empty_campaign_ids": self.empty_campaigns,
            "skipped_campaign_ids": self.skipped_campaigns,
            "errors": self.errors,
        }


def _batches(values: list[int], size: int = 50) -> list[list[int]]:
    return [values[index : index + size] for index in range(0, len(values), size)]


def _campaign_ids(groups: Any) -> list[int]:
    return list(
        dict.fromkeys(item.advert_id for group in groups.adverts for item in group.advert_list)
    )


def _upsert_campaign(
    db: Session, account: SellerAccount, detail: CampaignDetail
) -> AdvertisingCampaign:
    campaign = db.scalar(
        select(AdvertisingCampaign).where(
            AdvertisingCampaign.seller_account_id == account.id,
            AdvertisingCampaign.external_campaign_id == detail.id,
        )
    )
    if campaign is None:
        campaign = AdvertisingCampaign(
            seller_account_id=account.id,
            external_campaign_id=detail.id,
            campaign_name=(detail.settings.name if detail.settings else None)
            or f"Campaign {detail.id}",
            status=CAMPAIGN_STATUS.get(detail.status, f"unknown_{detail.status}"),
        )
        db.add(campaign)
        db.flush()
    campaign.campaign_name = (
        detail.settings.name if detail.settings else None
    ) or campaign.campaign_name
    campaign.campaign_type = detail.bid_type
    campaign.payment_model = detail.settings.payment_type if detail.settings else None
    campaign.status = CAMPAIGN_STATUS.get(detail.status, f"unknown_{detail.status}")
    campaign.created_at_external = detail.timestamps.created if detail.timestamps else None
    campaign.updated_at_external = detail.timestamps.updated if detail.timestamps else None
    campaign.last_synced_at = datetime.now(UTC)
    for setting in detail.nm_settings:
        product = _product(db, setting.nm_id)
        if not db.scalar(
            select(CampaignProduct.id).where(
                CampaignProduct.campaign_id == campaign.id,
                CampaignProduct.product_id == product.id,
            )
        ):
            db.add(CampaignProduct(campaign_id=campaign.id, product_id=product.id))
    return campaign


def _product(db: Session, nm_id: int, name: str | None = None) -> Product:
    product = db.scalar(select(Product).where(Product.nm_id == nm_id))
    if product is None:
        product = Product(
            nm_id=nm_id,
            wb_url=f"https://www.wildberries.ru/catalog/{nm_id}/detail.aspx",
            title=name,
            ownership_type="own",
        )
        db.add(product)
        db.flush()
    elif name and not product.title:
        product.title = name
    return product


def _sum_optional(values: list[int | Decimal | None]) -> int | Decimal | None:
    present = [value for value in values if value is not None]
    return sum(present) if present else None


def _day_value(value: date | datetime) -> date:
    return value.date() if isinstance(value, datetime) else value


def _payload_hash(payload: dict[str, Any]) -> str:
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode()).hexdigest()


def _group_nm_stats(response: CampaignStatsResponse) -> dict[tuple[date, int], list[NMStat]]:
    grouped: defaultdict[tuple[date, int], list[NMStat]] = defaultdict(list)
    for day in response.days:
        stat_date = _day_value(day.date)
        for app in day.apps:
            for nm in app.nms:
                grouped[(stat_date, nm.nm_id)].append(nm)
    return dict(grouped)


def _upsert_daily_stat(
    db: Session,
    campaign: AdvertisingCampaign,
    stat_date: date,
    nm_id: int,
    rows: list[NMStat],
    job: SyncJob,
) -> str:
    product = _product(db, nm_id, next((row.name for row in rows if row.name), None))
    if not db.scalar(
        select(CampaignProduct.id).where(
            CampaignProduct.campaign_id == campaign.id,
            CampaignProduct.product_id == product.id,
        )
    ):
        db.add(CampaignProduct(campaign_id=campaign.id, product_id=product.id))
    impressions = _sum_optional([row.views for row in rows])
    clicks = _sum_optional([row.clicks for row in rows])
    spend = _sum_optional([row.sum for row in rows])
    add_to_cart = _sum_optional([row.atbs for row in rows])
    orders = _sum_optional([row.orders for row in rows])
    revenue = _sum_optional([row.sum_price for row in rows])
    app_nm_stats = [row.model_dump(mode="json", by_alias=True) for row in rows]
    raw_payload = {
        "source": "official_api",
        "external_campaign_id": campaign.external_campaign_id,
        "stat_date": stat_date.isoformat(),
        "nm_id": nm_id,
        "app_nm_stats": app_nm_stats,
        "schema_hash": schema_fingerprint(app_nm_stats),
    }
    digest = _payload_hash(raw_payload)
    now = datetime.now(UTC)
    existing = db.scalar(
        select(CampaignDailyStat).where(
            CampaignDailyStat.campaign_id == campaign.id,
            CampaignDailyStat.product_id == product.id,
            CampaignDailyStat.stat_date == stat_date,
        )
    )
    raw = RawMetrics(
        impressions=impressions if isinstance(impressions, int) else None,
        clicks=clicks if isinstance(clicks, int) else None,
        spend=spend if isinstance(spend, Decimal) else None,
        add_to_cart=add_to_cart if isinstance(add_to_cart, int) else None,
        orders=orders if isinstance(orders, int) else None,
        advertising_revenue=revenue if isinstance(revenue, Decimal) else None,
    )
    calculated = calculate_metrics(raw)
    values = {
        "impressions": raw.impressions,
        "clicks": raw.clicks,
        "spend": raw.spend,
        "add_to_cart": raw.add_to_cart,
        "orders": raw.orders,
        "advertising_revenue": raw.advertising_revenue,
        "ctr": calculated["ctr"],
        "cpc": calculated["cpc"],
        "cpm": calculated["cpm"],
        "conversion_rate": calculated["conversion_rate"],
        "cpo": calculated["cpo"],
        "roas": calculated["roas"],
        "drr": calculated["drr"],
        "raw_payload": raw_payload,
        "payload_hash": digest,
        "last_seen_at": now,
        "sync_job_id": job.id,
    }
    if existing is None:
        db.add(
            CampaignDailyStat(
                campaign_id=campaign.id,
                product_id=product.id,
                stat_date=stat_date,
                first_seen_at=now,
                data_revision=1,
                **values,
            )
        )
        return "inserted"
    changed = existing.payload_hash != digest
    if changed:
        for key, value in values.items():
            setattr(existing, key, value)
        existing.data_revision = (existing.data_revision or 1) + 1
        return "updated"
    existing.last_seen_at = now
    existing.sync_job_id = job.id
    return "unchanged"


async def run_official_sync(
    db: Session,
    account: SellerAccount,
    job: SyncJob,
    client: WildberriesClient,
    date_from: date,
    date_to: date,
    campaign_ids: list[int] | None = None,
) -> OfficialSyncResult:
    groups = await client.campaign_groups()
    selected_ids = list(dict.fromkeys(campaign_ids or _campaign_ids(groups)))
    details: list[CampaignDetail] = []
    for batch in _batches(selected_ids):
        details.extend(await client.campaigns(ids=batch))
    local_campaigns: dict[int, AdvertisingCampaign] = {}
    status_codes: dict[int, int] = {}
    for detail in details:
        campaign = _upsert_campaign(db, account, detail)
        local_campaigns[detail.id] = campaign
        status_codes[detail.id] = detail.status
    db.commit()
    result = OfficialSyncResult(status="success")
    windows = slice_date_range(date_from, date_to, 31)
    for external_id in selected_ids:
        campaign = local_campaigns.get(external_id)
        if campaign is None or status_codes.get(external_id) not in STAT_ELIGIBLE_STATUSES:
            result.skipped_campaigns.append(external_id)
            continue
        campaign_had_data = False
        try:
            for window_start, window_end in windows:
                responses = await client.campaign_stats([external_id], window_start, window_end)
                if responses:
                    campaign_had_data = True
                with db.begin_nested():
                    for response in responses:
                        for (stat_date, nm_id), rows in _group_nm_stats(response).items():
                            outcome = _upsert_daily_stat(db, campaign, stat_date, nm_id, rows, job)
                            result.processed += 1
                            setattr(result, outcome, getattr(result, outcome) + 1)
                db.commit()
            if not campaign_had_data:
                result.empty_campaigns.append(external_id)
        except (WBAPIError, ValueError) as exc:
            db.rollback()
            result.failed_campaigns.append(external_id)
            result.errors[str(external_id)] = f"{type(exc).__name__}: {exc}"
    if result.failed_campaigns:
        result.status = "partial_success" if result.processed else "failed"
    if not result.failed_campaigns:
        account.last_successful_cursor = date_to
    account.last_sync_at = datetime.now(UTC)
    db.commit()
    return result
