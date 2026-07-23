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
    last_observed_at: datetime | None
    formula: str
    disclaimer: str


CaptureSource = Literal["json_ld", "visible_dom", "manual"]
CaptureConfidence = Literal["high", "medium", "low"]


class BrowserCapturedField(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: Any = None
    source: CaptureSource
    confidence: CaptureConfidence
    selector_version: str = Field(min_length=1, max_length=120)
    warning: str | None = Field(default=None, max_length=500)
    original_parsed_value: Any = None
    manual_value: Any = None

    @field_validator("value", "original_parsed_value", "manual_value")
    @classmethod
    def limit_value(cls, value: Any) -> Any:
        if isinstance(value, str) and len(value) > 4000:
            raise ValueError("字段文本过长")
        if isinstance(value, list):
            if len(value) > 50 or any(
                not isinstance(item, str) or len(item) > 500 for item in value
            ):
                raise ValueError("字段列表过长")
        if isinstance(value, (dict, tuple, set)):
            raise ValueError("字段值类型不受支持")
        return value


class BrowserObservationPayloadBase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_url: str = Field(min_length=1, max_length=2000)
    client_observed_at: datetime
    fields: dict[str, BrowserCapturedField] = Field(min_length=1, max_length=40)
    confirmed: bool = False
    create_competitor: bool = False

    @field_validator("fields")
    @classmethod
    def safe_field_names(
        cls, fields: dict[str, BrowserCapturedField]
    ) -> dict[str, BrowserCapturedField]:
        for name in fields:
            if not name.replace("_", "").isalnum() or len(name) > 80:
                raise ValueError("字段名称不受支持")
        return fields


class BrowserProductObservationPayload(BrowserObservationPayloadBase):
    observation_type: Literal["product"]

    @field_validator("fields")
    @classmethod
    def product_fields_only(
        cls, fields: dict[str, BrowserCapturedField]
    ) -> dict[str, BrowserCapturedField]:
        allowed = {
            "nm_id",
            "title",
            "brand",
            "seller_name",
            "current_price",
            "original_price",
            "discount_percent",
            "rating",
            "review_count",
            "availability_status",
            "delivery_text",
            "promotion_labels",
            "main_image_url",
            "region",
            "notes",
        }
        unknown = set(fields) - allowed
        if unknown:
            raise ValueError(f"商品观察包含未知字段：{', '.join(sorted(unknown))}")
        return fields


class BrowserSearchObservationPayload(BrowserObservationPayloadBase):
    observation_type: Literal["search_position"]

    @field_validator("fields")
    @classmethod
    def search_fields_only(
        cls, fields: dict[str, BrowserCapturedField]
    ) -> dict[str, BrowserCapturedField]:
        allowed = {
            "target_nm_id",
            "keyword",
            "region",
            "page_number",
            "organic_position",
            "sponsored_detected",
            "sponsored_position",
            "confidence",
        }
        unknown = set(fields) - allowed
        if unknown:
            raise ValueError(f"搜索观察包含未知字段：{', '.join(sorted(unknown))}")
        return fields


BrowserObservationPayload = BrowserProductObservationPayload | BrowserSearchObservationPayload


class ProductSnapshotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    observed_at: datetime
    client_observed_at: datetime | None
    price: Decimal | None
    original_price: Decimal | None
    discount_percent: Decimal | None
    rating: Decimal | None
    review_count: int | None
    availability_status: str | None
    delivery_text: str | None
    promotion_labels: list[str] | None
    collection_status: str
    data_source: str
    collector_version: str | None
    selector_version: str | None
    source_url: str | None
    title: str | None
    brand: str | None
    seller_name: str | None
    main_image_url: str | None
    region: str | None
    notes: str | None
    field_confidence: dict[str, Any] | None
    parse_warnings: list[str] | None
    payload_hash: str | None
    first_seen_at: datetime
    last_seen_at: datetime
    deleted_at: datetime | None
    deleted_by: str | None
    deletion_reason: str | None


class BrowserObservationPreviewOut(BaseModel):
    observation_type: Literal["product", "search_position"]
    valid: bool
    normalized_fields: dict[str, Any]
    field_metadata: dict[str, BrowserCapturedField]
    errors: list[str]
    warnings: list[str]
    low_confidence_fields: list[str]
    product_id: int | None
    product_exists: bool
    ownership_type: str | None
    can_create_competitor: bool


class BrowserObservationCommitOut(BaseModel):
    observation_type: Literal["product", "search_position"]
    product_id: int
    snapshot_id: int | None = None
    ranking_id: int | None = None
    observed_at: datetime
    client_observed_at: datetime
    data_source: Literal["manual_browser_capture"] = "manual_browser_capture"
    duplicate: bool
    existing_snapshot_id: int | None = None


class BrowserPairingCodeOut(BaseModel):
    pairing_code: str
    expires_at: datetime
    expires_in: int


class BrowserPairRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pairing_code: str = Field(min_length=6, max_length=32)
    device_name: str = Field(min_length=1, max_length=160)


class BrowserPairOut(BaseModel):
    device_id: int
    device_name: str
    device_token: str
    token_masked: str
    expires_at: datetime
    permissions: list[str]


class BrowserDeviceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    token_masked: str
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime
    revoked_at: datetime | None


class BrowserExtensionConfigOut(BaseModel):
    api_version: str
    max_body_bytes: int
    allowed_hosts: list[str]
    manual_capture_enabled: bool
    automatic_public_collection_enabled: bool
    permissions: list[str]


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
