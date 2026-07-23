from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    expires_in: int


class ParseProductsRequest(BaseModel):
    inputs: list[str] = Field(min_length=1, max_length=100)

    @field_validator("inputs")
    @classmethod
    def trim_inputs(cls, values: list[str]) -> list[str]:
        return [value.strip() for value in values if value.strip()]


class ParsedProduct(BaseModel):
    input: str
    is_valid: bool
    nm_id: int | None = None
    normalized_url: str | None = None
    reason: str | None = None
    duplicate: bool = False


class ProductCreate(BaseModel):
    inputs: list[str] = Field(min_length=1, max_length=100)
    ownership_type: Literal["own", "competitor"]


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nm_id: int
    wb_url: str
    vendor_code: str | None
    title: str | None
    brand: str | None
    seller_name: str | None
    ownership_type: str
    current_price: Decimal | None
    original_price: Decimal | None
    discount_percent: Decimal | None
    rating: Decimal | None
    review_count: int | None
    image_url: str | None
    created_at: datetime
    updated_at: datetime


class ProductImportResult(BaseModel):
    parsed: ParsedProduct
    product: ProductOut | None = None


class PaginatedProducts(BaseModel):
    items: list[ProductOut]
    total: int
    page: int
    page_size: int
    pages: int


class AccountCreate(BaseModel):
    display_name: str = Field(min_length=1, max_length=160)
    token: str = Field(min_length=10, max_length=4096)
    token_category: str = Field(default="promotion", max_length=60)


class AccountOut(BaseModel):
    id: int
    display_name: str
    token_masked: str | None
    token_category: str
    status: str
    last_sync_at: datetime | None
    last_successful_cursor: date | None
    promotion_access: bool | None
    analytics_access: bool | None
    account_access: bool | None
    last_validated_at: datetime | None
    validation_failure_reason: str | None
    created_at: datetime


class CampaignOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    external_campaign_id: int
    campaign_name: str
    campaign_type: str | None
    payment_model: str | None
    status: str
    daily_budget: Decimal | None
    total_budget: Decimal | None
    last_synced_at: datetime | None


class SearchClusterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    campaign_id: int
    product_id: int
    cluster_name: str
    stat_date: date
    impressions: int | None
    clicks: int | None
    add_to_cart: int | None
    orders: int | None
    spend: Decimal | None
    ctr: Decimal | None
    cpc: Decimal | None
    cpm: Decimal | None
    conversion_rate: Decimal | None


class RecommendationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    entity_type: str
    entity_id: int
    recommendation_type: str
    title: str
    explanation: str
    evidence: dict[str, Any]
    confidence: str
    severity: str
    created_at: datetime
    acknowledged_at: datetime | None


class SyncRequest(BaseModel):
    mode: Literal["demo", "official"] = "demo"
    account_id: int | None = None
    date_from: date | None = None
    date_to: date | None = None
    campaign_ids: list[int] | None = Field(default=None, max_length=50)

    @field_validator("date_to")
    @classmethod
    def valid_range(cls, value: date | None, info):  # type: ignore[no-untyped-def]
        start = info.data.get("date_from")
        if value and start and value < start:
            raise ValueError("date_to must not be earlier than date_from")
        return value


class SyncJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    job_type: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    records_processed: int
    error_message: str | None
    retry_count: int
    duration_ms: int | None
    details: dict[str, Any] | None


class MetricSet(BaseModel):
    impressions: int | None
    clicks: int | None
    add_to_cart: int | None
    orders: int | None
    spend: Decimal | None
    advertising_revenue: Decimal | None
    ctr: Decimal | None
    cpc: Decimal | None
    cpm: Decimal | None
    add_to_cart_rate: Decimal | None
    conversion_rate: Decimal | None
    cpo: Decimal | None
    roas: Decimal | None
    drr: Decimal | None


class TrendPoint(MetricSet):
    date: date


class DashboardOut(BaseModel):
    source: Literal["demo", "official_api"]
    timezone: str
    currency: str
    date_from: date
    date_to: date
    summary: MetricSet
    trend: list[TrendPoint]
    last_sync_at: datetime | None
    last_successful_sync_at: datetime | None
    coverage_date_from: date | None
    coverage_date_to: date | None
    completeness_percent: Decimal
    anomaly_count: int
    data_quality_status: Literal["valid", "warning", "invalid", "unknown"]
    is_demo: bool
    official_api_data: bool
    includes_estimates: bool
    products_count: int
    campaigns_count: int


class HealthOut(BaseModel):
    status: Literal["healthy", "degraded"]
    database: str
    demo_mode: bool
    external_api: str
    public_collector: str
    latest_sync: SyncJobOut | None
    api_error_count: int = 0
    rate_limit_count: int = 0
    collector_failure_count: int = 0


class CompetitorActivityOut(BaseModel):
    product_id: int
    score: Decimal | None
    confidence: Literal["low", "medium", "high"]
    sample_count: int
    distinct_timepoints: int
    first_observed_at: datetime | None
    last_observed_at: datetime | None
    formula: str
    disclaimer: str
    explanation: str


CollectionFrequency = Literal["manual", "daily", "twice_daily", "weekly"]


class CompetitorMonitoringConfigUpdate(BaseModel):
    enabled: bool | None = None
    region: str | None = Field(default=None, min_length=1, max_length=160)
    keywords: list[str] | None = Field(default=None, max_length=20)
    collection_frequency: CollectionFrequency | None = None
    max_search_pages: int | None = Field(default=None, ge=1, le=3)
    collect_product_page: bool | None = None
    collect_search_position: bool | None = None
    save_evidence: bool | None = None

    @field_validator("region")
    @classmethod
    def trim_region(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @field_validator("keywords")
    @classmethod
    def normalize_keywords(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        normalized: list[str] = []
        seen: set[str] = set()
        for value in values:
            item = value.strip()
            key = item.casefold()
            if item and key not in seen:
                normalized.append(item)
                seen.add(key)
        if len(normalized) > 20:
            raise ValueError("最多允许 20 个关键词")
        return normalized


class CompetitorMonitoringConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    enabled: bool
    region: str
    keywords: list[str]
    collection_frequency: CollectionFrequency
    max_search_pages: int
    collect_product_page: bool
    collect_search_position: bool
    save_evidence: bool
    last_collected_at: datetime | None
    next_collection_at: datetime | None
    consecutive_failures: int
    auto_paused: bool
    created_at: datetime
    updated_at: datetime


class CollectionJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    job_type: str
    status: Literal[
        "queued", "running", "success", "partial_success", "failed", "blocked", "cancelled"
    ]
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    attempts: int
    error_code: str | None
    error_message: str | None
    collector_version: str | None
    selector_version: str | None
    records_created: int
    records_updated: int
    evidence_path: str | None
    duration_ms: int | None


class CollectionQueuedOut(BaseModel):
    job_id: int
    status: Literal["queued"] = "queued"


class ProductSnapshotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    observed_at: datetime
    price: Decimal | None
    original_price: Decimal | None
    discount_percent: Decimal | None
    rating: Decimal | None
    review_count: int | None
    availability_status: str | None
    delivery_text: str | None
    promotion_labels: list[str] | None
    collection_status: str
    payload_hash: str | None
    first_seen_at: datetime
    last_seen_at: datetime


class SearchPositionObservationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    keyword: str
    region: str
    observed_at: datetime
    organic_position: int | None
    page_number: int | None
    sponsored_detected: bool | None
    sponsored_position: int | None
    evidence: dict[str, Any] | None
    collection_status: str
    selector_version: str | None


class CompetitorCollectionStatusOut(BaseModel):
    product: ProductOut
    public_collection_enabled: bool
    config: CompetitorMonitoringConfigOut
    latest_job: CollectionJobOut | None
    activity: CompetitorActivityOut
    snapshots: list[ProductSnapshotOut]
    rankings: list[SearchPositionObservationOut]
    collected_field_count: int


class ErrorBody(BaseModel):
    code: str
    message: str
    request_id: str | None = None
    details: Any = None


class DataQualityIssue(BaseModel):
    code: str
    status: Literal["valid", "warning", "invalid", "unknown"]
    scope: str
    stat_date: date | None = None
    observed_value: str | None = None
    message: str


class DataQualityReport(BaseModel):
    status: Literal["valid", "warning", "invalid", "unknown"]
    generated_at: datetime
    date_from: date
    date_to: date
    coverage_date_from: date | None
    coverage_date_to: date | None
    completeness_percent: Decimal
    anomaly_count: int
    last_successful_sync_at: datetime | None
    is_demo: bool
    official_api_data: bool
    includes_estimates: bool
    issues: list[DataQualityIssue]


class MetricReconciliationItem(BaseModel):
    metric: str
    platform_raw_value: Decimal | int | None
    local_value: Decimal | int | None
    difference: Decimal | None
    difference_percent: Decimal | None
    unit: str
    possible_reason: str


class MetricReconciliationReport(BaseModel):
    date_from: date
    date_to: date
    currency: str
    spend_tax_treatment: Literal["unknown", "tax_included", "tax_excluded"]
    order_scope: str
    items: list[MetricReconciliationItem]
