from __future__ import annotations

from collections import Counter
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import CampaignDailyStat, SyncJob
from app.schemas.api import DataQualityIssue, DataQualityReport


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def evaluate_data_quality(
    db: Session, date_from: date, date_to: date, settings: Settings
) -> DataQualityReport:
    rows = list(
        db.scalars(
            select(CampaignDailyStat).where(CampaignDailyStat.stat_date.between(date_from, date_to))
        ).all()
    )
    issues: list[DataQualityIssue] = []
    dates = {row.stat_date for row in rows}
    cursor = date_from
    while cursor <= date_to:
        if cursor not in dates:
            issues.append(
                DataQualityIssue(
                    code="date_gap",
                    status="warning",
                    scope="portfolio",
                    stat_date=cursor,
                    message="该日期没有活动统计记录；不自动补 0。",
                )
            )
        cursor += timedelta(days=1)

    duplicates = db.execute(
        select(
            CampaignDailyStat.campaign_id,
            CampaignDailyStat.product_id,
            CampaignDailyStat.stat_date,
            func.count(CampaignDailyStat.id),
        )
        .where(CampaignDailyStat.stat_date.between(date_from, date_to))
        .group_by(
            CampaignDailyStat.campaign_id,
            CampaignDailyStat.product_id,
            CampaignDailyStat.stat_date,
        )
        .having(func.count(CampaignDailyStat.id) > 1)
    ).all()
    for campaign_id, product_id, stat_date, count in duplicates:
        issues.append(
            DataQualityIssue(
                code="duplicate_record",
                status="invalid",
                scope=f"campaign:{campaign_id}/product:{product_id}",
                stat_date=stat_date,
                observed_value=str(count),
                message="同一活动、商品和日期存在重复统计记录。",
            )
        )

    schema_hashes: set[str] = set()
    for row in rows:
        scope = f"campaign:{row.campaign_id}/product:{row.product_id}"
        if row.spend is not None and row.spend < 0:
            issues.append(
                DataQualityIssue(
                    code="negative_spend",
                    status="invalid",
                    scope=scope,
                    stat_date=row.stat_date,
                    observed_value=str(row.spend),
                    message="广告花费为负数；保留原记录并要求核查。",
                )
            )
        if row.clicks is not None and row.impressions is not None and row.clicks > row.impressions:
            issues.append(
                DataQualityIssue(
                    code="clicks_exceed_impressions",
                    status="invalid",
                    scope=scope,
                    stat_date=row.stat_date,
                    message="点击数大于曝光数。",
                )
            )
        if row.orders is not None and row.clicks is not None and row.orders > row.clicks:
            issues.append(
                DataQualityIssue(
                    code="orders_exceed_clicks",
                    status="warning",
                    scope=scope,
                    stat_date=row.stat_date,
                    message="订单数大于点击数，可能与归因窗口或回补有关。",
                )
            )
        if row.spend is not None and row.spend > 0 and row.impressions is None:
            issues.append(
                DataQualityIssue(
                    code="spend_without_impressions",
                    status="warning",
                    scope=scope,
                    stat_date=row.stat_date,
                    message="存在花费但曝光字段缺失；CPC 活动或权限差异需核实。",
                )
            )
        if (
            row.advertising_revenue is not None
            and row.advertising_revenue > 0
            and row.orders is None
        ):
            issues.append(
                DataQualityIssue(
                    code="revenue_without_orders",
                    status="warning",
                    scope=scope,
                    stat_date=row.stat_date,
                    message="存在广告收入但订单字段缺失。",
                )
            )
        raw = row.raw_payload or {}
        source_timezone = raw.get("source_timezone")
        if source_timezone and source_timezone != settings.default_timezone:
            issues.append(
                DataQualityIssue(
                    code="timezone_mismatch",
                    status="warning",
                    scope=scope,
                    stat_date=row.stat_date,
                    observed_value=str(source_timezone),
                    message=f"源时区与系统时区 {settings.default_timezone} 不一致。",
                )
            )
        if raw.get("source") == "official_api" and raw.get("schema_hash"):
            schema_hashes.add(str(raw["schema_hash"]))
    if len(schema_hashes) > 1:
        issues.append(
            DataQualityIssue(
                code="payload_schema_changed",
                status="warning",
                scope="official_api",
                observed_value=str(len(schema_hashes)),
                message="所选范围内检测到多种官方 payload schema hash。",
            )
        )

    last_success = db.scalar(
        select(func.max(SyncJob.finished_at)).where(SyncJob.status == "success")
    )
    aware_success = _aware(last_success)
    if aware_success is None:
        issues.append(
            DataQualityIssue(
                code="sync_status_unknown",
                status="unknown",
                scope="sync",
                message="尚无成功同步记录。",
            )
        )
    elif datetime.now(UTC) - aware_success > timedelta(hours=24):
        issues.append(
            DataQualityIssue(
                code="stale_sync",
                status="warning",
                scope="sync",
                observed_value=aware_success.isoformat(),
                message="最近一次成功同步已超过 24 小时。",
            )
        )

    collector_jobs = list(
        db.scalars(
            select(SyncJob)
            .where(SyncJob.job_type.like("public%"))
            .order_by(SyncJob.started_at.desc())
            .limit(3)
        ).all()
    )
    if len(collector_jobs) == 3 and all(job.status == "failed" for job in collector_jobs):
        issues.append(
            DataQualityIssue(
                code="collector_repeated_failure",
                status="warning",
                scope="public_collector",
                message="公开采集器最近 3 次任务均失败；不会自动绕过访问限制。",
            )
        )

    severities = Counter(issue.status for issue in issues)
    if severities["invalid"]:
        overall = "invalid"
    elif not rows:
        overall = "unknown"
    elif severities["warning"]:
        overall = "warning"
    elif severities["unknown"]:
        overall = "unknown"
    else:
        overall = "valid"
    expected_days = (date_to - date_from).days + 1
    completeness = (Decimal(len(dates)) / Decimal(expected_days) * 100).quantize(Decimal("0.1"))
    return DataQualityReport(
        status=overall,
        generated_at=datetime.now(UTC),
        date_from=date_from,
        date_to=date_to,
        coverage_date_from=min(dates) if dates else None,
        coverage_date_to=max(dates) if dates else None,
        completeness_percent=completeness,
        anomaly_count=sum(1 for issue in issues if issue.status in {"warning", "invalid"}),
        last_successful_sync_at=last_success,
        is_demo=settings.demo_mode,
        official_api_data=any(
            (row.raw_payload or {}).get("source") == "official_api" for row in rows
        ),
        includes_estimates=False,
        issues=issues,
    )
