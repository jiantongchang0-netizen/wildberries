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
    last_observed_at: datetime | None,
) -> dict[str, object]:
    confidence = "low" if samples < 5 else "medium" if samples < 15 else "high"
    score = None
    if samples >= 3:
        score = (
            sponsored_rate * Decimal("35")
            + keyword_coverage * Decimal("20")
            + position_stability * Decimal("15")
            + time_coverage * Decimal("10")
            + ranking_signal * Decimal("10")
            + price_signal * Decimal("5")
            + content_signal * Decimal("5")
        ).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return {
        "score": score,
        "confidence": confidence,
        "sample_count": samples,
        "last_observed_at": last_observed_at,
        "formula": FORMULA,
        "disclaimer": "估算结果；不代表竞品真实费用、预算、出价、CPC 或 ROAS。",
    }
