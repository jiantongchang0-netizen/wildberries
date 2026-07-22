from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal("0")
FOUR_PLACES = Decimal("0.0001")


def as_decimal(value: int | float | str | Decimal | None) -> Decimal | None:
    if value is None:
        return None
    return value if isinstance(value, Decimal) else Decimal(str(value))


def safe_divide(
    numerator: int | float | str | Decimal | None,
    denominator: int | float | str | Decimal | None,
    multiplier: int | Decimal = 1,
) -> Decimal | None:
    left, right = as_decimal(numerator), as_decimal(denominator)
    if left is None or right is None or right == ZERO:
        return None
    return (left / right * Decimal(multiplier)).quantize(FOUR_PLACES, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class RawMetrics:
    impressions: int | None = None
    clicks: int | None = None
    spend: Decimal | None = None
    add_to_cart: int | None = None
    orders: int | None = None
    advertising_revenue: Decimal | None = None


def calculate_metrics(raw: RawMetrics) -> dict[str, Decimal | int | None]:
    return {
        "impressions": raw.impressions,
        "clicks": raw.clicks,
        "add_to_cart": raw.add_to_cart,
        "orders": raw.orders,
        "spend": raw.spend,
        "advertising_revenue": raw.advertising_revenue,
        "ctr": safe_divide(raw.clicks, raw.impressions),
        "cpc": safe_divide(raw.spend, raw.clicks),
        "cpm": safe_divide(raw.spend, raw.impressions, 1000),
        "add_to_cart_rate": safe_divide(raw.add_to_cart, raw.clicks),
        "conversion_rate": safe_divide(raw.orders, raw.clicks),
        "cpo": safe_divide(raw.spend, raw.orders),
        "roas": safe_divide(raw.advertising_revenue, raw.spend),
        "drr": safe_divide(raw.spend, raw.advertising_revenue),
    }


def period_change(current: Decimal | None, previous: Decimal | None) -> Decimal | None:
    if current is None or previous is None or previous == ZERO:
        return None
    return ((current - previous) / previous).quantize(FOUR_PLACES, rounding=ROUND_HALF_UP)


def moving_average(values: list[Decimal | None], window: int) -> list[Decimal | None]:
    """Calendar-window average; missing points break the window instead of becoming zero."""
    if window < 1:
        raise ValueError("window must be positive")
    output: list[Decimal | None] = []
    for index in range(len(values)):
        start = index - window + 1
        current = values[max(start, 0) : index + 1]
        if start < 0 or len(current) != window or any(item is None for item in current):
            output.append(None)
            continue
        total = sum((item for item in current if item is not None), Decimal("0"))
        output.append((total / Decimal(window)).quantize(FOUR_PLACES, rounding=ROUND_HALF_UP))
    return output
