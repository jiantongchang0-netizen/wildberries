from __future__ import annotations

import csv
import io
from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    AdvertisingCampaign,
    CampaignDailyStat,
    Product,
    ProductSnapshot,
    Recommendation,
    SearchClusterStat,
    SearchPositionObservation,
)
from app.services.analytics.data_quality import evaluate_data_quality

HEADER_FILL = PatternFill("solid", fgColor="4C1D95")
HEADER_FONT = Font(color="FFFFFF", bold=True)
SOURCE_LABELS = {
    "demo": "演示数据",
    "official_api": "官方 API 数据",
    "public": "公开观察数据",
    "public_observation": "公开观察数据",
    "estimate": "估算数据",
    "estimated": "估算数据",
}


def _as_cell(value: object) -> object:
    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.replace(tzinfo=None)
    return float(value) if isinstance(value, Decimal) else value


def _source_label(metadata: dict[str, object] | None, fallback: str) -> str:
    source = str((metadata or {}).get("source", "")).strip().lower()
    if not source:
        return fallback
    return SOURCE_LABELS.get(source, "未知数据来源")


def _summary_source_label(labels: Iterable[str]) -> str:
    distinct = set(labels)
    if not distinct:
        return "无数据"
    if len(distinct) == 1:
        return distinct.pop()
    return "混合数据"


def _finish_sheet(
    ws,
    *,
    money_columns: Iterable[int] = (),
    percent_columns: Iterable[int] = (),
    wrap_columns: Iterable[int] = (),
    minimum_width: int = 12,
) -> None:  # type: ignore[no-untyped-def]
    ws.freeze_panes = "A2"
    if ws.max_row and ws.max_column:
        ws.auto_filter.ref = ws.dimensions
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for column_index in range(1, ws.max_column + 1):
        values = [
            str(ws.cell(row, column_index).value or "")
            for row in range(1, min(ws.max_row, 100) + 1)
        ]
        ws.column_dimensions[get_column_letter(column_index)].width = min(
            max(minimum_width, max(map(len, values), default=8) + 2), 40
        )
    for column in wrap_columns:
        for row in range(2, ws.max_row + 1):
            ws.cell(row, column).alignment = Alignment(vertical="top", wrap_text=True)
    for column in money_columns:
        for row in range(2, ws.max_row + 1):
            ws.cell(row, column).number_format = '#,##0.00 "₽"'
    for column in percent_columns:
        for row in range(2, ws.max_row + 1):
            ws.cell(row, column).number_format = "0.00%"


def build_excel(db: Session, date_from: date, date_to: date) -> bytes:
    settings = get_settings()
    configured_record_label = "演示数据" if settings.demo_mode else "官方 API 数据"
    wb = Workbook()
    wb.remove(wb.active)

    products = list(db.scalars(select(Product).order_by(Product.id)).all())
    campaigns = list(db.scalars(select(AdvertisingCampaign).order_by(AdvertisingCampaign.id)).all())
    daily = list(
        db.scalars(
            select(CampaignDailyStat)
            .where(CampaignDailyStat.stat_date.between(date_from, date_to))
            .order_by(CampaignDailyStat.stat_date, CampaignDailyStat.campaign_id)
        ).all()
    )
    clusters = list(
        db.scalars(
            select(SearchClusterStat)
            .where(SearchClusterStat.stat_date.between(date_from, date_to))
            .order_by(SearchClusterStat.stat_date, SearchClusterStat.cluster_name)
        ).all()
    )

    product_labels = [
        "演示数据"
        if settings.demo_mode
        else ("官方 API 数据" if row.ownership_type == "own" else "公开观察数据")
        for row in products
    ]
    campaign_labels = [configured_record_label for _ in campaigns]
    daily_labels = [_source_label(row.raw_payload, configured_record_label) for row in daily]

    ws = wb.create_sheet("Summary")
    ws.append(["字段", "值", "数据性质"])
    ws.append(["日期范围", f"{date_from.isoformat()} — {date_to.isoformat()}", "系统参数"])
    ws.append(["商品数", len(products), _summary_source_label(product_labels)])
    ws.append(["活动数", len(campaigns), _summary_source_label(campaign_labels)])
    ws.append(["日报记录数", len(daily), _summary_source_label(daily_labels)])
    ws.append(["声明", "竞品数据仅为公开观察；活跃度为估算，不是费用事实。", "合规说明"])
    _finish_sheet(ws, wrap_columns=(1, 2, 3))

    ws = wb.create_sheet("Products")
    ws.append(
        [
            "ID",
            "nmId",
            "标题",
            "品牌",
            "类型",
            "当前价",
            "原价",
            "折扣",
            "评分",
            "评论数",
            "数据标签",
        ]
    )
    for row, source_label in zip(products, product_labels, strict=True):
        ws.append(
            [
                row.id,
                row.nm_id,
                row.title,
                row.brand,
                row.ownership_type,
                _as_cell(row.current_price),
                _as_cell(row.original_price),
                _as_cell(row.discount_percent),
                _as_cell(row.rating),
                row.review_count,
                source_label,
            ]
        )
    _finish_sheet(ws, money_columns=(6, 7), percent_columns=(8,))

    ws = wb.create_sheet("Campaigns")
    ws.append(
        [
            "ID",
            "外部活动 ID",
            "名称",
            "类型",
            "支付模式",
            "状态",
            "日预算",
            "总预算",
            "最后同步",
            "数据来源",
        ]
    )
    for row, source_label in zip(campaigns, campaign_labels, strict=True):
        ws.append(
            [
                row.id,
                row.external_campaign_id,
                row.campaign_name,
                row.campaign_type,
                row.payment_model,
                row.status,
                _as_cell(row.daily_budget),
                _as_cell(row.total_budget),
                _as_cell(row.last_synced_at),
                source_label,
            ]
        )
    _finish_sheet(ws, money_columns=(7, 8))

    ws = wb.create_sheet("Daily Statistics")
    headers = [
        "日期",
        "活动 ID",
        "商品 ID",
        "曝光",
        "点击",
        "花费",
        "加购",
        "订单",
        "广告收入",
        "CTR",
        "CPC",
        "CPM",
        "转化率",
        "CPO",
        "ROAS",
        "DRR",
        "数据来源",
    ]
    ws.append(headers)
    for row, source_label in zip(daily, daily_labels, strict=True):
        ws.append(
            [
                row.stat_date,
                row.campaign_id,
                row.product_id,
                row.impressions,
                row.clicks,
                _as_cell(row.spend),
                row.add_to_cart,
                row.orders,
                _as_cell(row.advertising_revenue),
                _as_cell(row.ctr),
                _as_cell(row.cpc),
                _as_cell(row.cpm),
                _as_cell(row.conversion_rate),
                _as_cell(row.cpo),
                _as_cell(row.roas),
                _as_cell(row.drr),
                source_label,
            ]
        )
    _finish_sheet(
        ws,
        money_columns=(6, 9, 11, 12, 14),
        percent_columns=(10, 13, 16),
        wrap_columns=(17,),
    )

    ws = wb.create_sheet("Search Clusters")
    ws.append(
        [
            "日期",
            "活动 ID",
            "商品 ID",
            "搜索簇",
            "曝光",
            "点击",
            "花费",
            "加购",
            "订单",
            "CTR",
            "CPC",
            "CPM",
            "转化率",
            "数据来源",
        ]
    )
    for row in clusters:
        ws.append(
            [
                row.stat_date,
                row.campaign_id,
                row.product_id,
                row.cluster_name,
                row.impressions,
                row.clicks,
                _as_cell(row.spend),
                row.add_to_cart,
                row.orders,
                _as_cell(row.ctr),
                _as_cell(row.cpc),
                _as_cell(row.cpm),
                _as_cell(row.conversion_rate),
                configured_record_label,
            ]
        )
    _finish_sheet(ws, money_columns=(7, 11, 12), percent_columns=(10, 13))

    ws = wb.create_sheet("Competitor Observations")
    ws.append(
        [
            "商品 ID",
            "观察时间",
            "价格",
            "原价",
            "折扣",
            "评分",
            "评论数",
            "可售状态",
            "促销标签",
            "采集状态",
            "数据标签",
        ]
    )
    for row in db.scalars(select(ProductSnapshot).order_by(ProductSnapshot.observed_at)).all():
        ws.append(
            [
                row.product_id,
                _as_cell(row.observed_at),
                _as_cell(row.price),
                _as_cell(row.original_price),
                _as_cell(row.discount_percent),
                _as_cell(row.rating),
                row.review_count,
                row.availability_status,
                ", ".join(row.promotion_labels or []),
                row.collection_status,
                _source_label(
                    row.raw_payload,
                    "演示数据" if settings.demo_mode else "公开观察数据",
                ),
            ]
        )
    _finish_sheet(ws, money_columns=(3, 4), percent_columns=(5,))

    ws = wb.create_sheet("Search Positions")
    ws.append(
        [
            "商品 ID",
            "关键词",
            "地区",
            "观察时间",
            "自然排名",
            "页码",
            "发现推广",
            "推广位",
            "状态",
            "数据标签",
        ]
    )
    for row in db.scalars(
        select(SearchPositionObservation).order_by(SearchPositionObservation.observed_at)
    ).all():
        ws.append(
            [
                row.product_id,
                row.keyword,
                row.region,
                _as_cell(row.observed_at),
                row.organic_position,
                row.page_number,
                row.sponsored_detected,
                row.sponsored_position,
                row.collection_status,
                _source_label(
                    row.evidence,
                    "演示数据" if settings.demo_mode else "公开观察数据",
                ),
            ]
        )
    _finish_sheet(ws)

    ws = wb.create_sheet("Recommendations")
    ws.append(["实体", "类型", "标题", "解释", "置信度", "严重度", "证据", "创建时间", "数据标签"])
    for row in db.scalars(select(Recommendation).order_by(Recommendation.created_at.desc())).all():
        ws.append(
            [
                f"{row.entity_type}:{row.entity_id}",
                row.recommendation_type,
                row.title,
                row.explanation,
                row.confidence,
                row.severity,
                str(row.evidence),
                _as_cell(row.created_at),
                _source_label(
                    row.evidence,
                    "演示数据" if settings.demo_mode else "估算数据",
                ),
            ]
        )
    _finish_sheet(ws)

    ws = wb.create_sheet("Data Quality")
    quality = evaluate_data_quality(db, date_from, date_to, settings)
    ws.append(["状态", "检查代码", "范围", "日期", "观测值", "说明"])
    ws.append(
        [
            quality.status,
            "scan_summary",
            "portfolio",
            f"{date_from} — {date_to}",
            f"完整度 {quality.completeness_percent}%",
            f"实际扫描发现 {quality.anomaly_count} 个异常、{len(quality.issues)} 个问题。",
        ]
    )
    for issue in quality.issues:
        ws.append(
            [
                issue.status,
                issue.code,
                issue.scope,
                issue.stat_date,
                issue.observed_value,
                issue.message,
            ]
        )
    _finish_sheet(ws, wrap_columns=(2, 3, 5, 6))

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def build_csv(db: Session, date_from: date, date_to: date) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "date",
            "campaign_id",
            "product_id",
            "impressions",
            "clicks",
            "spend_rub",
            "add_to_cart",
            "orders",
            "advertising_revenue_rub",
            "ctr",
            "cpc",
            "cpm",
            "conversion_rate",
            "cpo",
            "roas",
            "drr",
            "source",
        ]
    )
    rows = db.scalars(
        select(CampaignDailyStat)
        .where(CampaignDailyStat.stat_date.between(date_from, date_to))
        .order_by(CampaignDailyStat.stat_date, CampaignDailyStat.campaign_id)
    ).all()
    for row in rows:
        writer.writerow(
            [
                row.stat_date,
                row.campaign_id,
                row.product_id,
                row.impressions,
                row.clicks,
                row.spend,
                row.add_to_cart,
                row.orders,
                row.advertising_revenue,
                row.ctr,
                row.cpc,
                row.cpm,
                row.conversion_rate,
                row.cpo,
                row.roas,
                row.drr,
                (row.raw_payload or {}).get("source", "official_api"),
            ]
        )
    return buffer.getvalue().encode("utf-8-sig")
