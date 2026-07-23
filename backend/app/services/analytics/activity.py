from __future__ import annotations

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

FORMULA = (
    "35%推广出现频率 + 20%关键词覆盖 + 15%位置稳定性 + 10%时间覆盖 + "
    "10%排名变化 + 5%价格折扣变化 + 5%内容评论变化"
)


def activity_score(
    *,
    samples: int,
    sponsored_rate: Decimal,
    keyword_coverage: Decimal,
    position_stability: Decimal,
    time_coverage: Decimal,
    ranking_signal: Decimal,
    price_signal: Decimal,
    content_signal: Decimal,
    distinct_timepoints: int,
    first_observed_at: datetime | None,
    last_observed_at: datetime | None,
) -> dict[str, object]:
    confidence = "low" if samples < 5 else "medium" if samples < 15 else "high"
    score = None
    if samples >= 3 and distinct_timepoints >= 2:
        score = (
            sponsored_rate * Decimal("35")
            + keyword_coverage * Decimal("20")
            + position_stability * Decimal("15")
            + time_coverage * Decimal("10")
            + ranking_signal * Decimal("10")
            + price_signal * Decimal("5")
            + content_signal * Decimal("5")
        ).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    if samples < 3:
        explanation = "样本不足，至少需要 3 次有效公开观察，并覆盖 2 个不同时间点。"
    elif distinct_timepoints < 2:
        explanation = "时间覆盖不足，至少需要覆盖 2 个不同时间点。"
    else:
        explanation = f"基于 {samples} 次有效公开观察和 {distinct_timepoints} 个时间点估算。"
    return {
        "score": score,
        "confidence": confidence,
        "sample_count": samples,
        "distinct_timepoints": distinct_timepoints,
        "first_observed_at": first_observed_at,
        "last_observed_at": last_observed_at,
        "formula": FORMULA,
        "disclaimer": "公开页面推导值；不代表竞品真实费用、预算、出价、CPC 或 ROAS。",
        "explanation": explanation,
    }
