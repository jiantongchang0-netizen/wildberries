from decimal import Decimal

from app.services.analytics.metrics import (
    RawMetrics,
    calculate_metrics,
    moving_average,
    period_change,
    safe_divide,
)


def test_metric_formulas() -> None:
    result = calculate_metrics(RawMetrics(1000, 50, Decimal("500"), 10, 5, Decimal("2500")))
    assert result["ctr"] == Decimal("0.0500")
    assert result["cpc"] == Decimal("10.0000")
    assert result["cpm"] == Decimal("500.0000")
    assert result["add_to_cart_rate"] == Decimal("0.2000")
    assert result["conversion_rate"] == Decimal("0.1000")
    assert result["cpo"] == Decimal("100.0000")
    assert result["roas"] == Decimal("5.0000")
    assert result["drr"] == Decimal("0.2000")


def test_zero_and_missing_denominators_return_none() -> None:
    assert safe_divide(1, 0) is None
    assert safe_divide(None, 3) is None
    result = calculate_metrics(RawMetrics(0, 0, Decimal("0"), 0, 0, Decimal("0")))
    assert result["ctr"] is None
    assert result["cpc"] is None
    assert result["roas"] is None
    assert result["drr"] is None


def test_period_change() -> None:
    assert period_change(Decimal("120"), Decimal("100")) == Decimal("0.2000")
    assert period_change(Decimal("1"), Decimal("0")) is None


def test_moving_average_preserves_gaps() -> None:
    assert moving_average([Decimal("1"), Decimal("2"), Decimal("3"), None, Decimal("5")], 3) == [
        None,
        None,
        Decimal("2.0000"),
        None,
        None,
    ]
