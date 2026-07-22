from __future__ import annotations

import math
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AdvertisingCampaign,
    CampaignDailyStat,
    CampaignProduct,
    Product,
    ProductSnapshot,
    PublicPromotionObservation,
    Recommendation,
    SearchClusterStat,
    SearchPositionObservation,
    SyncJob,
)
from app.services.analytics.metrics import RawMetrics, calculate_metrics
from app.services.analytics.recommendations import evaluate_metrics

OWN_PRODUCTS = [
    (100000101, "Женская базовая футболка", "NOVA", Decimal("1290")),
    (100000102, "Кроссовки городские", "VOLT", Decimal("3490")),
    (100000103, "Рюкзак для ноутбука", "ARK", Decimal("2790")),
]
COMPETITORS = [
    (200000201, "Футболка оверсайз", "MONO", Decimal("1390")),
    (200000202, "Кроссовки повседневные", "STEP", Decimal("3290")),
    (200000203, "Рюкзак городской", "NORD", Decimal("2590")),
]
CAMPAIGNS = [
    (900001, "Поиск · футболки", "auction", "cpm", "active", Decimal("4500")),
    (900002, "Каталог · обувь", "auction", "cpc", "active", Decimal("6000")),
    (900003, "Рюкзаки · рост", "auction", "cpm", "paused", Decimal("3500")),
    (900004, "Ретаргетинг · лидеры", "unified", "cpc", "active", Decimal("5000")),
]
CLUSTERS = {
    100000101: ["женская футболка", "базовая футболка", "футболка оверсайз"],
    100000102: ["кроссовки женские", "городские кроссовки", "обувь на каждый день"],
    100000103: ["рюкзак для ноутбука", "городской рюкзак", "рюкзак унисекс"],
}


def _q(value: float | int) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def seed_demo(db: Session) -> int:
    if db.scalar(select(Product.id).where(Product.nm_id == OWN_PRODUCTS[0][0])):
        return 0
    today = datetime.now(UTC).date()
    products: dict[int, Product] = {}
    for index, (nm_id, title, brand, price) in enumerate(OWN_PRODUCTS + COMPETITORS):
        ownership = "own" if index < 3 else "competitor"
        product = Product(
            nm_id=nm_id,
            wb_url=f"https://www.wildberries.ru/catalog/{nm_id}/detail.aspx",
            vendor_code=f"DEMO-{nm_id}",
            title=title,
            brand=brand,
            seller_name="Demo Seller" if ownership == "own" else f"Public Seller {index - 2}",
            ownership_type=ownership,
            current_price=price,
            original_price=(price * Decimal("1.24")).quantize(Decimal("0.01")),
            discount_percent=Decimal("0.19"),
            rating=Decimal("4.7") - Decimal(index % 3) * Decimal("0.1"),
            review_count=840 + index * 217,
            image_url=None,
        )
        db.add(product)
        db.flush()
        products[nm_id] = product

    campaigns: list[AdvertisingCampaign] = []
    for external_id, name, kind, payment, status, budget in CAMPAIGNS:
        campaign = AdvertisingCampaign(
            external_campaign_id=external_id,
            campaign_name=name,
            campaign_type=kind,
            payment_model=payment,
            status=status,
            daily_budget=budget,
            total_budget=budget * Decimal("7"),
            last_synced_at=datetime.now(UTC),
        )
        db.add(campaign)
        db.flush()
        campaigns.append(campaign)

    for index, campaign in enumerate(campaigns):
        linked = products[OWN_PRODUCTS[index % 3][0]]
        db.add(CampaignProduct(campaign_id=campaign.id, product_id=linked.id))

    records = 0
    for day_index in range(30):
        stat_date = today - timedelta(days=29 - day_index)
        for campaign_index, campaign in enumerate(campaigns):
            nm_id = OWN_PRODUCTS[campaign_index % 3][0]
            product = products[nm_id]
            wave = 1 + math.sin((day_index + campaign_index) / 4) * 0.16
            impressions = int((7800 + campaign_index * 950 + day_index * 45) * wave)
            clicks = int(impressions * (0.022 + campaign_index * 0.0025))
            carts = int(clicks * (0.11 + (day_index % 4) * 0.008))
            orders = max(1, int(carts * (0.42 - campaign_index * 0.035)))
            spend = _q(clicks * (Decimal("13.5") + Decimal(campaign_index) * Decimal("1.8")))
            revenue = _q(orders * OWN_PRODUCTS[campaign_index % 3][3] * Decimal("1.06"))
            raw = RawMetrics(impressions, clicks, spend, carts, orders, revenue)
            metrics = calculate_metrics(raw)
            db.add(
                CampaignDailyStat(
                    campaign_id=campaign.id,
                    product_id=product.id,
                    stat_date=stat_date,
                    impressions=impressions,
                    clicks=clicks,
                    spend=spend,
                    add_to_cart=carts,
                    orders=orders,
                    advertising_revenue=revenue,
                    ctr=metrics["ctr"],
                    cpc=metrics["cpc"],
                    cpm=metrics["cpm"],
                    conversion_rate=metrics["conversion_rate"],
                    cpo=metrics["cpo"],
                    roas=metrics["roas"],
                    drr=metrics["drr"],
                    raw_payload={"source": "demo", "fixture_version": "2026-07-21.v1"},
                )
            )
            records += 1
            for cluster_index, cluster in enumerate(CLUSTERS[nm_id]):
                share = Decimal(str(0.48 - cluster_index * 0.12))
                c_impressions = int(impressions * float(share))
                c_clicks = int(clicks * float(share))
                c_spend = _q(spend * share)
                c_carts = int(carts * float(share))
                c_orders = int(orders * float(share))
                c_metrics = calculate_metrics(
                    RawMetrics(c_impressions, c_clicks, c_spend, c_carts, c_orders, None)
                )
                db.add(
                    SearchClusterStat(
                        campaign_id=campaign.id,
                        product_id=product.id,
                        cluster_name=cluster,
                        stat_date=stat_date,
                        impressions=c_impressions,
                        clicks=c_clicks,
                        add_to_cart=c_carts,
                        orders=c_orders,
                        spend=c_spend,
                        ctr=c_metrics["ctr"],
                        cpc=c_metrics["cpc"],
                        cpm=c_metrics["cpm"],
                        conversion_rate=c_metrics["conversion_rate"],
                    )
                )

        observed_at = datetime.combine(stat_date, time(hour=8), UTC)
        for competitor_index, (nm_id, _, _, price) in enumerate(COMPETITORS):
            product = products[nm_id]
            adjusted = price + Decimal((day_index % 7) * 20 - 60)
            db.add(
                ProductSnapshot(
                    product_id=product.id,
                    observed_at=observed_at,
                    price=adjusted,
                    original_price=(price * Decimal("1.25")).quantize(Decimal("0.01")),
                    discount_percent=Decimal("0.18") + Decimal(day_index % 3) / Decimal("100"),
                    rating=product.rating,
                    review_count=(product.review_count or 0) + day_index * (3 + competitor_index),
                    availability_status="available",
                    delivery_text="Доставка завтра",
                    promotion_labels=["Публичная промо-метка"] if day_index % 3 == 0 else [],
                    raw_payload={"source": "demo"},
                    collection_status="success",
                )
            )
            sponsored = (day_index + competitor_index) % 3 != 0
            db.add(
                SearchPositionObservation(
                    product_id=product.id,
                    keyword=["футболка", "кроссовки", "рюкзак"][competitor_index],
                    region="Москва",
                    observed_at=observed_at,
                    organic_position=9 + competitor_index * 4 + day_index % 5,
                    page_number=1,
                    sponsored_detected=sponsored,
                    sponsored_position=(3 + competitor_index) if sponsored else None,
                    evidence={
                        "source": "demo",
                        "summary": "合成搜索结果观察",
                        "region": "Москва",
                        "query": ["футболка", "кроссовки", "рюкзак"][competitor_index],
                        "max_pages": 1,
                        "logged_in": False,
                        "personalization_risk": True,
                        "public_sponsored_marker_detected": sponsored,
                        "sample_size": 1,
                    },
                    collection_status="success",
                )
            )
            if sponsored:
                db.add(
                    PublicPromotionObservation(
                        product_id=product.id,
                        observed_at=observed_at,
                        label="Реклама",
                        placement_type="search",
                        evidence={"source": "demo", "position": 3 + competitor_index},
                        source_url="https://www.wildberries.ru/",
                    )
                )

    total_raw = RawMetrics(310000, 8300, Decimal("128400"), 1040, 417, Decimal("684900"))
    for item in evaluate_metrics(total_raw):
        db.add(
            Recommendation(
                entity_type="portfolio",
                entity_id=1,
                recommendation_type=item.recommendation_type,
                title=item.title,
                explanation=item.explanation,
                evidence={
                    **item.evidence,
                    "trigger_rule": item.recommendation_type,
                    "suggested_action": item.suggested_action,
                    "risk": item.risk,
                    "date_range": f"{today - timedelta(days=29)}/{today}",
                    "source": "demo",
                },
                confidence=item.confidence,
                severity=item.severity,
            )
        )
    now = datetime.now(UTC)
    db.add_all(
        [
            SyncJob(
                job_type="demo_initial",
                status="success",
                started_at=now - timedelta(minutes=14),
                finished_at=now - timedelta(minutes=13, seconds=48),
                records_processed=records,
                duration_ms=12_000,
            ),
            SyncJob(
                job_type="public_observation",
                status="failed",
                started_at=now - timedelta(days=1),
                finished_at=now - timedelta(days=1) + timedelta(seconds=20),
                records_processed=0,
                error_message="演示失败记录：公开页面暂时不可用，未尝试绕过访问限制",
                retry_count=3,
                duration_ms=20_000,
            ),
        ]
    )
    db.commit()
    return records
