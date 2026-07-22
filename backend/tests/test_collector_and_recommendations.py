from decimal import Decimal

import pytest

from app.services.analytics.metrics import RawMetrics
from app.services.analytics.recommendations import RuleContext, evaluate_metrics, evaluate_rules
from app.services.competitor.collectors import (
    FixturePublicCollector,
    page_is_blocked,
    parse_public_json_ld,
)


@pytest.mark.asyncio
async def test_fixture_public_collector_is_explicit_demo() -> None:
    result = await FixturePublicCollector().collect_product(12345678, region="Москва")
    assert result.nm_id == 12345678
    assert result.evidence["source"] == "demo"
    assert result.evidence["region"] == "Москва"


def test_rule_engine_returns_evidence_and_risk() -> None:
    rows = evaluate_metrics(
        RawMetrics(10000, 50, Decimal("8000"), 2, 1, Decimal("10000")),
        target_drr=Decimal("0.18"),
    )
    assert {row.recommendation_type for row in rows} >= {
        "high_impressions_low_ctr",
        "drr_above_threshold",
    }
    assert all(row.evidence and row.suggested_action and row.risk for row in rows)


def test_advanced_rule_families_are_implemented() -> None:
    rows = evaluate_rules(
        RuleContext(
            current=RawMetrics(5000, 200, Decimal("6000"), 30, 0, Decimal("1000")),
            previous=RawMetrics(5000, 200, Decimal("3000"), 30, 2, Decimal("8000")),
            zero_order_cluster_spend=Decimal("1500"),
            budget_spent_ratio=Decimal("0.9"),
            day_elapsed_ratio=Decimal("0.4"),
            hours_without_order=96,
            organic_rank_delta=-8,
            sponsored_impressions_delta=Decimal("-0.3"),
            price_change=Decimal("0.1"),
            conversion_change=Decimal("-0.25"),
        )
    )
    kinds = {row.recommendation_type for row in rows}
    assert {
        "cpc_up_orders_flat",
        "cluster_spend_no_orders",
        "budget_exhausting_early",
        "clicks_long_without_sales",
        "organic_and_paid_visibility_down",
        "conversion_worse_after_price_change",
        "roas_below_threshold",
    } <= kinds


def test_public_collector_prefers_structured_data_and_detects_blocks() -> None:
    parsed = parse_public_json_ld(
        [
            """{
              "@type":"Product","name":"Public product","brand":{"name":"Brand"},
              "image":["https://example.test/image.jpg"],
              "offers":{"price":"900","highPrice":"1000","availability":"https://schema.org/InStock"},
              "aggregateRating":{"ratingValue":"4.8","reviewCount":"123"}
            }"""
        ]
    )
    assert parsed["title"] == "Public product"
    assert parsed["discount_percent"] == Decimal("0.1")
    assert parsed["review_count"] == 123
    assert page_is_blocked(url="https://example.test/captcha", title="", body_text="")
    assert not page_is_blocked(url="https://example.test/product", title="Product", body_text="ok")
