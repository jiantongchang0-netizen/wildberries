from __future__ import annotations

import hmac
import time
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.security import (
    check_login_rate_limit,
    clear_login_failures,
    create_admin_session,
    decrypt_token,
    encrypt_token,
    mask_secret,
    record_login_failure,
    require_admin,
)
from app.db.session import get_db
from app.models import (
    AdvertisingCampaign,
    CampaignDailyStat,
    CollectionJob,
    Product,
    ProductSnapshot,
    Recommendation,
    SearchClusterStat,
    SearchPositionObservation,
    SellerAccount,
    SyncJob,
)
from app.repositories.products import ProductRepository, pages
from app.schemas.api import (
    AccountCreate,
    AccountOut,
    CampaignOut,
    CollectionJobOut,
    CollectionQueuedOut,
    CompetitorActivityOut,
    CompetitorCollectionStatusOut,
    CompetitorMonitoringConfigOut,
    CompetitorMonitoringConfigUpdate,
    DashboardOut,
    DataQualityReport,
    HealthOut,
    LoginRequest,
    LoginResponse,
    MetricReconciliationReport,
    MetricSet,
    PaginatedProducts,
    ParsedProduct,
    ParseProductsRequest,
    ProductCreate,
    ProductImportResult,
    ProductOut,
    RecommendationOut,
    SearchClusterOut,
    SearchPositionObservationOut,
    SyncJobOut,
    SyncRequest,
    TrendPoint,
)
from app.services.analytics.data_quality import evaluate_data_quality
from app.services.analytics.metrics import RawMetrics, calculate_metrics
from app.services.analytics.reconciliation import build_reconciliation
from app.services.competitor.collection import (
    ActiveCollectionJobError,
    collected_field_count,
    competitor_activity_data,
    create_collection_job,
    ensure_monitoring_config,
    execute_collection_job,
    next_collection_at,
)
from app.services.demo import seed_demo
from app.services.exports.report import build_csv, build_excel
from app.services.wildberries.client import WBAPIError, WildberriesClient
from app.services.wildberries.official_sync import run_official_sync
from app.services.wildberries.parser import parse_many
from app.services.wildberries.validation import CredentialValidationReport, validate_credentials

public_router = APIRouter()
protected_router = APIRouter(dependencies=[Depends(require_admin)])
Db = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


@public_router.post("/auth/login", response_model=LoginResponse, tags=["auth"])
def login(payload: LoginRequest, request: Request, settings: AppSettings) -> LoginResponse:
    client_id = request.client.host if request.client else "unknown"
    check_login_rate_limit(client_id, settings)
    valid = hmac.compare_digest(payload.username, settings.admin_username) and hmac.compare_digest(
        payload.password, settings.admin_password
    )
    if not valid:
        record_login_failure(client_id)
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    clear_login_failures(client_id)
    return LoginResponse(
        access_token=create_admin_session(settings),
        username=settings.admin_username,
        expires_in=settings.session_ttl_seconds,
    )


@public_router.get("/system/health", response_model=HealthOut, tags=["system"])
def health(db: Db, settings: AppSettings) -> HealthOut:
    database_status = "healthy"
    try:
        db.execute(text("SELECT 1"))
    except Exception:  # pragma: no cover - depends on infrastructure
        database_status = "unavailable"
    latest = (
        db.scalar(select(SyncJob).order_by(SyncJob.started_at.desc()).limit(1))
        if database_status == "healthy"
        else None
    )
    return HealthOut(
        status="healthy" if database_status == "healthy" else "degraded",
        database=database_status,
        demo_mode=settings.demo_mode,
        external_api="not_checked" if not settings.wb_api_token else "configured_not_probed",
        public_collector="enabled" if settings.public_collection_enabled else "disabled",
        latest_sync=SyncJobOut.model_validate(latest) if latest else None,
    )


@protected_router.post("/products/parse", response_model=list[ParsedProduct], tags=["products"])
def parse_products(payload: ParseProductsRequest) -> list[ParsedProduct]:
    return parse_many(payload.inputs)


@protected_router.post(
    "/products",
    response_model=list[ProductImportResult],
    status_code=status.HTTP_201_CREATED,
    tags=["products"],
)
def create_products(payload: ProductCreate, db: Db) -> list[ProductImportResult]:
    repository = ProductRepository(db)
    results: list[ProductImportResult] = []
    for parsed in parse_many(payload.inputs):
        product = None
        if parsed.is_valid and parsed.nm_id and parsed.normalized_url:
            product = repository.by_nm_id(parsed.nm_id)
            if product is None and not parsed.duplicate:
                product = repository.create(
                    nm_id=parsed.nm_id,
                    wb_url=parsed.normalized_url,
                    ownership_type=payload.ownership_type,
                )
            elif product is not None:
                parsed.duplicate = True
                parsed.reason = "商品已存在"
        results.append(
            ProductImportResult(
                parsed=parsed,
                product=ProductOut.model_validate(product) if product else None,
            )
        )
    db.commit()
    return results


@protected_router.get("/products", response_model=PaginatedProducts, tags=["products"])
def list_products(
    db: Db,
    settings: AppSettings,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1),
    ownership_type: Literal["own", "competitor"] | None = None,
    sort: Literal["updated_at", "created_at", "nm_id", "current_price"] = "updated_at",
    direction: Literal["asc", "desc"] = "desc",
) -> PaginatedProducts:
    page_size = min(page_size, settings.max_page_size)
    items, total = ProductRepository(db).list(
        page=page,
        page_size=page_size,
        ownership_type=ownership_type,
        sort=sort,
        direction=direction,
    )
    return PaginatedProducts(
        items=[ProductOut.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages(total, page_size),
    )


@protected_router.get("/products/{product_id}", response_model=ProductOut, tags=["products"])
def get_product(product_id: int, db: Db) -> ProductOut:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(404, "商品不存在")
    return ProductOut.model_validate(product)


@protected_router.get("/competitors", response_model=PaginatedProducts, tags=["competitors"])
def list_competitors(
    db: Db,
    settings: AppSettings,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1),
) -> PaginatedProducts:
    page_size = min(page_size, settings.max_page_size)
    items, total = ProductRepository(db).list(
        page=page,
        page_size=page_size,
        ownership_type="competitor",
        sort="updated_at",
        direction="desc",
    )
    return PaginatedProducts(
        items=[ProductOut.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages(total, page_size),
    )


@protected_router.post("/accounts", response_model=AccountOut, status_code=201, tags=["accounts"])
def create_account(payload: AccountCreate, db: Db, settings: AppSettings) -> AccountOut:
    account = SellerAccount(
        display_name=payload.display_name,
        token_reference=encrypt_token(payload.token, settings),
        token_masked=mask_secret(payload.token),
        token_category=payload.token_category,
        status="active",
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return AccountOut(
        id=account.id,
        display_name=account.display_name,
        token_masked=mask_secret(payload.token),
        token_category=account.token_category,
        status=account.status,
        last_sync_at=account.last_sync_at,
        last_successful_cursor=account.last_successful_cursor,
        promotion_access=account.promotion_access,
        analytics_access=account.analytics_access,
        account_access=account.account_access,
        last_validated_at=account.last_validated_at,
        validation_failure_reason=account.validation_failure_reason,
        created_at=account.created_at,
    )


@protected_router.get("/accounts", response_model=list[AccountOut], tags=["accounts"])
def list_accounts(db: Db) -> list[AccountOut]:
    accounts = db.scalars(select(SellerAccount).order_by(SellerAccount.created_at.desc())).all()
    return [
        AccountOut(
            id=item.id,
            display_name=item.display_name,
            token_masked=item.token_masked,
            token_category=item.token_category,
            status=item.status,
            last_sync_at=item.last_sync_at,
            last_successful_cursor=item.last_successful_cursor,
            promotion_access=item.promotion_access,
            analytics_access=item.analytics_access,
            account_access=item.account_access,
            last_validated_at=item.last_validated_at,
            validation_failure_reason=item.validation_failure_reason,
            created_at=item.created_at,
        )
        for item in accounts
    ]


@protected_router.post(
    "/accounts/{account_id}/validate",
    response_model=CredentialValidationReport,
    tags=["accounts"],
)
async def validate_account(
    account_id: int, db: Db, settings: AppSettings
) -> CredentialValidationReport:
    account = db.get(SellerAccount, account_id)
    if account is None:
        raise HTTPException(404, "账户不存在")
    token = decrypt_token(account.token_reference, settings)
    kwargs = {
        "promotion_token": token if account.token_category == "promotion" else "",
        "analytics_token": token if account.token_category == "analytics" else "",
        "unified_token": token if account.token_category not in {"promotion", "analytics"} else "",
        "settings": settings,
    }
    report = await validate_credentials(**kwargs)
    account.promotion_access = report.promotion_access
    account.analytics_access = report.analytics_access
    account.account_access = report.account_access
    account.last_validated_at = report.validated_at
    failures = [
        item.error_code
        for item in report.tested_endpoints
        if item.status != "accessible" and item.error_code
    ]
    account.validation_failure_reason = ", ".join(failures) if failures else None
    account.status = "validated" if account.account_access else "validation_failed"
    db.commit()
    return report


@protected_router.get("/campaigns", response_model=list[CampaignOut], tags=["campaigns"])
def campaigns(
    db: Db,
    status_filter: str | None = Query(None, alias="status"),
    payment_model: str | None = None,
) -> list[CampaignOut]:
    query = select(AdvertisingCampaign)
    if status_filter:
        query = query.where(AdvertisingCampaign.status == status_filter)
    if payment_model:
        query = query.where(AdvertisingCampaign.payment_model == payment_model)
    rows = db.scalars(query.order_by(AdvertisingCampaign.campaign_name)).all()
    return [CampaignOut.model_validate(row) for row in rows]


def _date_range(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    end = date_to or datetime.now(UTC).date()
    start = date_from or end - timedelta(days=29)
    if end < start or (end - start).days > 365:
        raise HTTPException(422, "日期范围无效或超过 365 天")
    return start, end


@protected_router.get("/stats/dashboard", response_model=DashboardOut, tags=["analytics"])
def dashboard(
    db: Db,
    settings: AppSettings,
    date_from: date | None = None,
    date_to: date | None = None,
) -> DashboardOut:
    start, end = _date_range(date_from, date_to)
    rows = db.execute(
        select(
            CampaignDailyStat.stat_date,
            func.sum(CampaignDailyStat.impressions),
            func.sum(CampaignDailyStat.clicks),
            func.sum(CampaignDailyStat.spend),
            func.sum(CampaignDailyStat.add_to_cart),
            func.sum(CampaignDailyStat.orders),
            func.sum(CampaignDailyStat.advertising_revenue),
        )
        .where(CampaignDailyStat.stat_date.between(start, end))
        .group_by(CampaignDailyStat.stat_date)
        .order_by(CampaignDailyStat.stat_date)
    ).all()
    trend: list[TrendPoint] = []
    total = RawMetrics(0, 0, Decimal("0"), 0, 0, Decimal("0"))
    sums = [0, 0, Decimal("0"), 0, 0, Decimal("0")]
    for row in rows:
        raw = RawMetrics(row[1], row[2], row[3], row[4], row[5], row[6])
        trend.append(TrendPoint(date=row[0], **calculate_metrics(raw)))
        for index, value in enumerate(row[1:]):
            sums[index] += value or 0
    if rows:
        total = RawMetrics(sums[0], sums[1], sums[2], sums[3], sums[4], sums[5])
    last_sync = db.scalar(select(func.max(SyncJob.finished_at)))
    quality = evaluate_data_quality(db, start, end, settings)
    return DashboardOut(
        source="demo" if settings.demo_mode else "official_api",
        timezone=settings.default_timezone,
        currency=settings.default_currency,
        date_from=start,
        date_to=end,
        summary=MetricSet(**calculate_metrics(total)),
        trend=trend,
        last_sync_at=last_sync,
        last_successful_sync_at=quality.last_successful_sync_at,
        coverage_date_from=quality.coverage_date_from,
        coverage_date_to=quality.coverage_date_to,
        completeness_percent=quality.completeness_percent,
        anomaly_count=quality.anomaly_count,
        data_quality_status=quality.status,
        is_demo=settings.demo_mode,
        official_api_data=quality.official_api_data,
        includes_estimates=False,
        products_count=db.scalar(select(func.count(Product.id))) or 0,
        campaigns_count=db.scalar(select(func.count(AdvertisingCampaign.id))) or 0,
    )


@protected_router.get("/data-quality", response_model=DataQualityReport, tags=["analytics"])
def data_quality(
    db: Db,
    settings: AppSettings,
    date_from: date | None = None,
    date_to: date | None = None,
) -> DataQualityReport:
    start, end = _date_range(date_from, date_to)
    return evaluate_data_quality(db, start, end, settings)


@protected_router.get(
    "/stats/reconciliation", response_model=MetricReconciliationReport, tags=["analytics"]
)
def metric_reconciliation(
    db: Db,
    settings: AppSettings,
    date_from: date | None = None,
    date_to: date | None = None,
) -> MetricReconciliationReport:
    start, end = _date_range(date_from, date_to)
    return build_reconciliation(db, start, end, settings.default_currency)


@protected_router.get("/search-clusters", response_model=list[SearchClusterOut], tags=["analytics"])
def search_clusters(
    db: Db,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = Query(100, ge=1, le=500),
) -> list[SearchClusterOut]:
    start, end = _date_range(date_from, date_to)
    rows = db.scalars(
        select(SearchClusterStat)
        .where(SearchClusterStat.stat_date.between(start, end))
        .order_by(SearchClusterStat.stat_date.desc(), SearchClusterStat.spend.desc())
        .limit(limit)
    ).all()
    return [SearchClusterOut.model_validate(row) for row in rows]


@protected_router.get(
    "/recommendations", response_model=list[RecommendationOut], tags=["recommendations"]
)
def recommendations(
    db: Db,
    severity: Literal["info", "warning", "critical"] | None = None,
    confidence: Literal["low", "medium", "high"] | None = None,
) -> list[RecommendationOut]:
    query = select(Recommendation)
    if severity:
        query = query.where(Recommendation.severity == severity)
    if confidence:
        query = query.where(Recommendation.confidence == confidence)
    rows = db.scalars(query.order_by(Recommendation.created_at.desc())).all()
    return [RecommendationOut.model_validate(row) for row in rows]


@protected_router.get(
    "/competitors/{product_id}/activity", response_model=CompetitorActivityOut, tags=["competitors"]
)
def competitor_activity(product_id: int, db: Db) -> CompetitorActivityOut:
    product = db.get(Product, product_id)
    if product is None or product.ownership_type != "competitor":
        raise HTTPException(404, "竞品不存在")
    return CompetitorActivityOut(product_id=product_id, **competitor_activity_data(db, product_id))


def _competitor_or_404(db: Session, product_id: int) -> Product:
    product = db.get(Product, product_id)
    if product is None or product.ownership_type != "competitor":
        raise HTTPException(404, "竞品不存在")
    return product


@protected_router.get(
    "/competitors/{product_id}/monitoring-config",
    response_model=CompetitorMonitoringConfigOut,
    tags=["competitors"],
)
def get_monitoring_config(
    product_id: int, db: Db, settings: AppSettings
) -> CompetitorMonitoringConfigOut:
    product = _competitor_or_404(db, product_id)
    config = ensure_monitoring_config(db, product, settings=settings)
    db.commit()
    return CompetitorMonitoringConfigOut.model_validate(config)


@protected_router.patch(
    "/competitors/{product_id}/monitoring-config",
    response_model=CompetitorMonitoringConfigOut,
    tags=["competitors"],
)
def update_monitoring_config(
    product_id: int,
    payload: CompetitorMonitoringConfigUpdate,
    db: Db,
    settings: AppSettings,
) -> CompetitorMonitoringConfigOut:
    product = _competitor_or_404(db, product_id)
    config = ensure_monitoring_config(db, product, settings=settings)
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("max_search_pages", 1) > settings.competitor_max_search_pages:
        raise HTTPException(422, f"最大搜索页数不能超过 {settings.competitor_max_search_pages}")
    for field, value in updates.items():
        setattr(config, field, value)
    now = datetime.now(UTC)
    if config.enabled and config.auto_paused and updates.get("enabled") is True:
        config.auto_paused = False
        config.consecutive_failures = 0
    if not config.enabled or config.collection_frequency == "manual":
        config.next_collection_at = None
    elif any(field in updates for field in ("enabled", "collection_frequency")):
        config.next_collection_at = next_collection_at(config.collection_frequency, now)
    db.commit()
    db.refresh(config)
    return CompetitorMonitoringConfigOut.model_validate(config)


@protected_router.post(
    "/competitors/{product_id}/collect",
    response_model=CollectionQueuedOut,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["competitors"],
)
def collect_competitor_now(
    product_id: int,
    background_tasks: BackgroundTasks,
    db: Db,
    settings: AppSettings,
) -> CollectionQueuedOut:
    product = _competitor_or_404(db, product_id)
    if not settings.public_collection_enabled:
        raise HTTPException(403, "公开采集未启用")
    ensure_monitoring_config(db, product, settings=settings)
    try:
        job = create_collection_job(db, product.id, job_type="manual")
    except ActiveCollectionJobError as exc:
        raise HTTPException(409, f"竞品已有进行中的采集任务 #{exc.job_id}") from exc
    job_id = job.id
    factory = sessionmaker(bind=db.get_bind(), autoflush=False, expire_on_commit=False)
    db.commit()
    background_tasks.add_task(
        execute_collection_job,
        job_id,
        factory,
        settings=settings,
    )
    return CollectionQueuedOut(job_id=job_id)


@protected_router.get(
    "/collection-jobs/{job_id}", response_model=CollectionJobOut, tags=["competitors"]
)
def collection_job_status(job_id: int, db: Db) -> CollectionJobOut:
    job = db.get(CollectionJob, job_id)
    if job is None:
        raise HTTPException(404, "采集任务不存在")
    return CollectionJobOut.model_validate(job)


@protected_router.get(
    "/competitors/{product_id}/collection-status",
    response_model=CompetitorCollectionStatusOut,
    tags=["competitors"],
)
def competitor_collection_status(
    product_id: int, db: Db, settings: AppSettings
) -> CompetitorCollectionStatusOut:
    product = _competitor_or_404(db, product_id)
    config = ensure_monitoring_config(db, product, settings=settings)
    latest_job = db.scalar(
        select(CollectionJob)
        .where(CollectionJob.product_id == product_id)
        .order_by(CollectionJob.created_at.desc(), CollectionJob.id.desc())
        .limit(1)
    )
    snapshots = list(
        db.scalars(
            select(ProductSnapshot)
            .where(ProductSnapshot.product_id == product_id)
            .order_by(ProductSnapshot.observed_at.desc())
            .limit(50)
        ).all()
    )
    rankings = list(
        db.scalars(
            select(SearchPositionObservation)
            .where(SearchPositionObservation.product_id == product_id)
            .order_by(SearchPositionObservation.observed_at.desc())
            .limit(100)
        ).all()
    )
    db.commit()
    return CompetitorCollectionStatusOut(
        product=ProductOut.model_validate(product),
        public_collection_enabled=settings.public_collection_enabled,
        config=CompetitorMonitoringConfigOut.model_validate(config),
        latest_job=CollectionJobOut.model_validate(latest_job) if latest_job else None,
        activity=CompetitorActivityOut(
            product_id=product_id, **competitor_activity_data(db, product_id)
        ),
        snapshots=snapshots,
        rankings=[SearchPositionObservationOut.model_validate(row) for row in rankings],
        collected_field_count=collected_field_count(snapshots[0] if snapshots else None),
    )


@protected_router.get("/search-observations", tags=["competitors"])
def search_observations(db: Db, limit: int = Query(100, ge=1, le=500)) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(SearchPositionObservation)
        .order_by(SearchPositionObservation.observed_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": row.id,
            "product_id": row.product_id,
            "keyword": row.keyword,
            "region": row.region,
            "observed_at": row.observed_at,
            "organic_position": row.organic_position,
            "page_number": row.page_number,
            "sponsored_detected": row.sponsored_detected,
            "sponsored_position": row.sponsored_position,
            "collection_status": row.collection_status,
            "source": "public_observation",
            "max_pages": (row.evidence or {}).get("max_pages"),
            "logged_in": (row.evidence or {}).get("logged_in"),
            "personalization_risk": (row.evidence or {}).get("personalization_risk"),
            "public_sponsored_marker_detected": (row.evidence or {}).get(
                "public_sponsored_marker_detected"
            ),
            "sample_size": (row.evidence or {}).get("sample_size"),
        }
        for row in rows
    ]


@protected_router.post("/sync", response_model=SyncJobOut, tags=["sync"])
async def run_sync(payload: SyncRequest, db: Db, settings: AppSettings) -> SyncJobOut:
    started = time.perf_counter()
    job = SyncJob(job_type=f"{payload.mode}_manual", status="running", started_at=datetime.now(UTC))
    db.add(job)
    db.commit()
    db.refresh(job)
    try:
        if payload.mode == "demo":
            processed = seed_demo(db)
        else:
            if not payload.account_id:
                raise HTTPException(422, "官方同步需要 account_id")
            account = db.get(SellerAccount, payload.account_id)
            if account is None:
                raise HTTPException(404, "账户不存在")
            if account.token_category == "analytics":
                raise HTTPException(403, "官方广告同步需要 Promotion 类只读 Token")
            end = payload.date_to or datetime.now(UTC).date()
            start = payload.date_from or end - timedelta(days=6)
            if (end - start).days > 365:
                raise HTTPException(422, "官方同步日期范围不能超过 365 天")
            token = decrypt_token(account.token_reference, settings)
            async with WildberriesClient(token, settings=settings) as client:
                await client.ping()
                result = await run_official_sync(
                    db,
                    account,
                    job,
                    client,
                    start,
                    end,
                    payload.campaign_ids,
                )
                processed = result.processed
                job.details = {**result.details(start, end), "account_id": account.id}
                job.status = result.status
        if payload.mode == "demo":
            job.status = "success"
        job.records_processed = processed
    except HTTPException:
        job.status = "failed"
        job.error_message = "同步请求参数或账户无效"
        raise
    except (WBAPIError, ValueError) as exc:
        job.status = "failed"
        job.error_message = str(exc)
        raise HTTPException(502, f"官方 API 同步失败：{exc}") from exc
    finally:
        job.finished_at = datetime.now(UTC)
        job.duration_ms = int((time.perf_counter() - started) * 1000)
        db.commit()
        db.refresh(job)
    return SyncJobOut.model_validate(job)


@protected_router.post("/sync/{job_id}/retry", response_model=SyncJobOut, tags=["sync"])
async def retry_sync(job_id: int, db: Db, settings: AppSettings) -> SyncJobOut:
    previous = db.get(SyncJob, job_id)
    details = previous.details if previous else None
    failed = details.get("failed_campaign_ids") if details else None
    if previous is None or previous.status not in {"failed", "partial_success"} or not failed:
        raise HTTPException(409, "该任务没有可续跑的失败活动")
    account_id = details.get("account_id")
    if not account_id:
        raise HTTPException(409, "无法确定失败任务所属账户")
    return await run_sync(
        SyncRequest(
            mode="official",
            account_id=account_id,
            campaign_ids=failed,
            date_from=date.fromisoformat(details["date_from"]),
            date_to=date.fromisoformat(details["date_to"]),
        ),
        db,
        settings,
    )


@protected_router.get("/sync", response_model=list[SyncJobOut], tags=["sync"])
def sync_jobs(db: Db, limit: int = Query(30, ge=1, le=100)) -> list[SyncJobOut]:
    rows = db.scalars(select(SyncJob).order_by(SyncJob.started_at.desc()).limit(limit)).all()
    return [SyncJobOut.model_validate(row) for row in rows]


@protected_router.get("/exports/excel", tags=["exports"])
def export_excel(db: Db, date_from: date | None = None, date_to: date | None = None) -> Response:
    start, end = _date_range(date_from, date_to)
    content = build_excel(db, start, end)
    filename = f"wb-ad-intelligence_{start}_{end}.xlsx"
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@protected_router.get("/exports/csv", tags=["exports"])
def export_csv(db: Db, date_from: date | None = None, date_to: date | None = None) -> Response:
    start, end = _date_range(date_from, date_to)
    content = build_csv(db, start, end)
    filename = f"wb-ad-intelligence_daily-statistics_{start}_{end}.csv"
    return Response(
        content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
