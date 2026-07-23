from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class SellerAccount(TimestampMixin, Base):
    __tablename__ = "seller_accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    display_name: Mapped[str] = mapped_column(String(160))
    token_reference: Mapped[str] = mapped_column(Text)
    token_masked: Mapped[str | None] = mapped_column(String(80))
    token_category: Mapped[str] = mapped_column(String(60), default="promotion")
    status: Mapped[str] = mapped_column(String(40), default="active", index=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_successful_cursor: Mapped[date | None] = mapped_column(Date)
    promotion_access: Mapped[bool | None]
    analytics_access: Mapped[bool | None]
    account_access: Mapped[bool | None]
    last_validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    validation_failure_reason: Mapped[str | None] = mapped_column(Text)


class Product(TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (Index("ix_products_ownership_updated", "ownership_type", "updated_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    nm_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    wb_url: Mapped[str] = mapped_column(String(500))
    vendor_code: Mapped[str | None] = mapped_column(String(160))
    title: Mapped[str | None] = mapped_column(String(500))
    brand: Mapped[str | None] = mapped_column(String(240))
    seller_name: Mapped[str | None] = mapped_column(String(240))
    ownership_type: Mapped[str] = mapped_column(String(20), index=True)
    current_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    original_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    discount_percent: Mapped[Decimal | None] = mapped_column(Numeric(7, 4))
    rating: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))
    review_count: Mapped[int | None]
    image_url: Mapped[str | None] = mapped_column(String(1000))
    snapshots: Mapped[list[ProductSnapshot]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )
    monitoring_config: Mapped[CompetitorMonitoringConfig | None] = relationship(
        back_populates="product", cascade="all, delete-orphan", uselist=False
    )


class ProductSnapshot(Base):
    __tablename__ = "product_snapshots"
    __table_args__ = (
        UniqueConstraint("product_id", "observed_at", name="uq_snapshot_product_time"),
        Index("ix_snapshot_product_time", "product_id", "observed_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    original_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    discount_percent: Mapped[Decimal | None] = mapped_column(Numeric(7, 4))
    rating: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))
    review_count: Mapped[int | None]
    availability_status: Mapped[str | None] = mapped_column(String(80))
    delivery_text: Mapped[str | None] = mapped_column(String(500))
    promotion_labels: Mapped[list[str] | None] = mapped_column(JSON)
    raw_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    collection_status: Mapped[str] = mapped_column(String(40), default="success")
    payload_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    product: Mapped[Product] = relationship(back_populates="snapshots")


class CompetitorMonitoringConfig(TimestampMixin, Base):
    __tablename__ = "competitor_monitoring_configs"
    __table_args__ = (Index("ix_competitor_monitoring_due", "enabled", "next_collection_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), unique=True, index=True
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    region: Mapped[str] = mapped_column(String(160), default="Москва")
    keywords: Mapped[list[str]] = mapped_column(JSON, default=list)
    collection_frequency: Mapped[str] = mapped_column(String(30), default="manual")
    max_search_pages: Mapped[int] = mapped_column(default=1)
    collect_product_page: Mapped[bool] = mapped_column(Boolean, default=True)
    collect_search_position: Mapped[bool] = mapped_column(Boolean, default=True)
    save_evidence: Mapped[bool] = mapped_column(Boolean, default=False)
    last_collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_collection_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    consecutive_failures: Mapped[int] = mapped_column(default=0)
    auto_paused: Mapped[bool] = mapped_column(Boolean, default=False)
    product: Mapped[Product] = relationship(back_populates="monitoring_config")


class CollectionJob(Base):
    __tablename__ = "collection_jobs"
    __table_args__ = (
        Index("ix_collection_job_product_created", "product_id", "created_at"),
        Index("ix_collection_job_status_created", "status", "created_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    job_type: Mapped[str] = mapped_column(String(40), default="manual")
    status: Mapped[str] = mapped_column(String(40), default="queued")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(default=0)
    error_code: Mapped[str | None] = mapped_column(String(80))
    error_message: Mapped[str | None] = mapped_column(Text)
    collector_version: Mapped[str | None] = mapped_column(String(120))
    selector_version: Mapped[str | None] = mapped_column(String(120))
    records_created: Mapped[int] = mapped_column(default=0)
    records_updated: Mapped[int] = mapped_column(default=0)
    evidence_path: Mapped[str | None] = mapped_column(String(1000))
    duration_ms: Mapped[int | None]


class AdvertisingCampaign(TimestampMixin, Base):
    __tablename__ = "advertising_campaigns"
    __table_args__ = (
        UniqueConstraint("seller_account_id", "external_campaign_id", name="uq_account_campaign"),
        Index("ix_campaign_status_synced", "status", "last_synced_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    seller_account_id: Mapped[int | None] = mapped_column(ForeignKey("seller_accounts.id"))
    external_campaign_id: Mapped[int] = mapped_column(BigInteger)
    campaign_name: Mapped[str] = mapped_column(String(300))
    campaign_type: Mapped[str | None] = mapped_column(String(80))
    payment_model: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(40), index=True)
    daily_budget: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    total_budget: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    created_at_external: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at_external: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CampaignProduct(Base):
    __tablename__ = "campaign_products"
    __table_args__ = (UniqueConstraint("campaign_id", "product_id", name="uq_campaign_product"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(
        ForeignKey("advertising_campaigns.id", ondelete="CASCADE")
    )
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))


class CampaignDailyStat(Base):
    __tablename__ = "campaign_daily_stats"
    __table_args__ = (
        UniqueConstraint("campaign_id", "product_id", "stat_date", name="uq_campaign_product_day"),
        Index("ix_daily_stat_date_campaign", "stat_date", "campaign_id"),
        Index("ix_daily_stat_product_date", "product_id", "stat_date"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(
        ForeignKey("advertising_campaigns.id", ondelete="CASCADE")
    )
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    stat_date: Mapped[date] = mapped_column(Date)
    impressions: Mapped[int | None]
    clicks: Mapped[int | None]
    spend: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    add_to_cart: Mapped[int | None]
    orders: Mapped[int | None]
    advertising_revenue: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    ctr: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    cpc: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    cpm: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    conversion_rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    cpo: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    roas: Mapped[Decimal | None] = mapped_column(Numeric(14, 6))
    drr: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    raw_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    payload_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    sync_job_id: Mapped[int | None] = mapped_column(ForeignKey("sync_jobs.id"))
    data_revision: Mapped[int] = mapped_column(default=1)


class SearchClusterStat(Base):
    __tablename__ = "search_cluster_stats"
    __table_args__ = (
        UniqueConstraint(
            "campaign_id", "product_id", "cluster_name", "stat_date", name="uq_cluster_day"
        ),
        Index("ix_cluster_product_date", "product_id", "stat_date"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("advertising_campaigns.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    cluster_name: Mapped[str] = mapped_column(String(500))
    stat_date: Mapped[date] = mapped_column(Date)
    impressions: Mapped[int | None]
    clicks: Mapped[int | None]
    add_to_cart: Mapped[int | None]
    orders: Mapped[int | None]
    spend: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    ctr: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    cpc: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    cpm: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    conversion_rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))


class SearchPositionObservation(Base):
    __tablename__ = "search_position_observations"
    __table_args__ = (
        UniqueConstraint("product_id", "keyword", "region", "observed_at", name="uq_position_obs"),
        Index("ix_position_keyword_region_time", "keyword", "region", "observed_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    keyword: Mapped[str] = mapped_column(String(500))
    region: Mapped[str] = mapped_column(String(160))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    organic_position: Mapped[int | None]
    page_number: Mapped[int | None]
    sponsored_detected: Mapped[bool | None]
    sponsored_position: Mapped[int | None]
    evidence: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    collection_status: Mapped[str] = mapped_column(String(40), default="success")
    selector_version: Mapped[str | None] = mapped_column(String(120))


class PublicPromotionObservation(Base):
    __tablename__ = "public_promotion_observations"
    __table_args__ = (Index("ix_promo_product_time", "product_id", "observed_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    label: Mapped[str] = mapped_column(String(240))
    placement_type: Mapped[str | None] = mapped_column(String(120))
    evidence: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    source_url: Mapped[str] = mapped_column(String(1000))


class SyncJob(Base):
    __tablename__ = "sync_jobs"
    __table_args__ = (Index("ix_sync_job_status_started", "status", "started_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    job_type: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(40))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    records_processed: Mapped[int] = mapped_column(default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    retry_count: Mapped[int] = mapped_column(default=0)
    duration_ms: Mapped[int | None]
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON)


class Recommendation(Base):
    __tablename__ = "recommendations"
    __table_args__ = (Index("ix_recommendation_severity_created", "severity", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[int]
    recommendation_type: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(300))
    explanation: Mapped[str] = mapped_column(Text)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON)
    confidence: Mapped[str] = mapped_column(String(20))
    severity: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
