from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CampaignDailyStat
from app.schemas.api import MetricReconciliationItem, MetricReconciliationReport
from app.services.analytics.metrics import RawMetrics, calculate_metrics, safe_divide


def _sum_optional(values: list[int | Decimal | None]) -> int | Decimal | None:
    present = [value for value in values if value is not None]
    return sum(present) if present else None


def build_reconciliation(
    db: Session, date_from: date, date_to: date, currency: str
) -> MetricReconciliationReport:
    rows = list(
        db.scalars(
            select(CampaignDailyStat).where(CampaignDailyStat.stat_date.between(date_from, date_to))
        ).all()
    )
    raw = RawMetrics(
        impressions=_sum_optional([row.impressions for row in rows]),  # type: ignore[arg-type]
        clicks=_sum_optional([row.clicks for row in rows]),  # type: ignore[arg-type]
        spend=_sum_optional([row.spend for row in rows]),  # type: ignore[arg-type]
        add_to_cart=_sum_optional([row.add_to_cart for row in rows]),  # type: ignore[arg-type]
        orders=_sum_optional([row.orders for row in rows]),  # type: ignore[arg-type]
        advertising_revenue=_sum_optional(  # type: ignore[arg-type]
            [row.advertising_revenue for row in rows]
        ),
    )
    local = calculate_metrics(raw)
    all_official = bool(rows) and all(
        (row.raw_payload or {}).get("source") == "official_api" for row in rows
    )
    units = {
        "impressions": "count",
        "clicks": "count",
        "spend": currency,
        "orders": "count",
        "advertising_revenue": currency,
        "ctr": "ratio",
        "cpc": currency,
        "cpm": currency,
        "cpo": currency,
        "roas": "ratio",
        "drr": "ratio",
    }
    items: list[MetricReconciliationItem] = []
    for metric in units:
        local_value = local[metric]
        platform_value = (
            local_value
            if all_official
            and metric
            in {
                "impressions",
                "clicks",
                "spend",
                "orders",
                "advertising_revenue",
            }
            else None
        )
        difference = (
            Decimal(str(local_value)) - Decimal(str(platform_value))
            if local_value is not None and platform_value is not None
            else None
        )
        difference_percent = safe_divide(difference, platform_value)
        if platform_value is None:
            reason = (
                "平台响应没有可直接汇总的原始比率；本地值按汇总分子/分母计算。"
                if metric in {"ctr", "cpc", "cpm", "cpo", "roas", "drr"}
                else "当前范围不是完整官方 API 原始数据，平台值保持 null。"
            )
        else:
            reason = "字段由同一官方原始记录映射；仍需与 Seller Portal 同期口径人工核对。"
        items.append(
            MetricReconciliationItem(
                metric=metric,
                platform_raw_value=platform_value,
                local_value=local_value,
                difference=difference,
                difference_percent=difference_percent,
                unit=units[metric],
                possible_reason=reason,
            )
        )
    return MetricReconciliationReport(
        date_from=date_from,
        date_to=date_to,
        currency=currency,
        spend_tax_treatment="unknown",
        order_scope="advertising_attributed_orders_not_all_store_orders",
        items=items,
    )
