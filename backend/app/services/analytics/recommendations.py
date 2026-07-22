from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.services.analytics.metrics import RawMetrics, calculate_metrics


@dataclass(frozen=True)
class RecommendationCandidate:
    recommendation_type: str
    title: str
    explanation: str
    evidence: dict[str, object]
    suggested_action: str
    risk: str
    confidence: str
    severity: str


@dataclass(frozen=True)
class RuleContext:
    current: RawMetrics
    previous: RawMetrics | None = None
    target_drr: Decimal = Decimal("0.18")
    target_roas: Decimal = Decimal("3.0")
    zero_order_cluster_spend: Decimal | None = None
    budget_spent_ratio: Decimal | None = None
    day_elapsed_ratio: Decimal | None = None
    hours_without_order: int | None = None
    organic_rank_delta: int | None = None
    sponsored_impressions_delta: Decimal | None = None
    price_change: Decimal | None = None
    conversion_change: Decimal | None = None


def finding(
    kind: str,
    title: str,
    explanation: str,
    evidence: dict[str, object],
    action: str,
    risk: str,
    confidence: str = "medium",
    severity: str = "warning",
) -> RecommendationCandidate:
    return RecommendationCandidate(
        kind, title, explanation, evidence, action, risk, confidence, severity
    )


def evaluate_metrics(
    raw: RawMetrics, *, target_drr: Decimal = Decimal("0.18")
) -> list[RecommendationCandidate]:
    return evaluate_rules(RuleContext(current=raw, target_drr=target_drr))


def evaluate_rules(context: RuleContext) -> list[RecommendationCandidate]:
    raw = context.current
    metrics = calculate_metrics(raw)
    findings: list[RecommendationCandidate] = []
    ctr = metrics["ctr"]
    conversion = metrics["conversion_rate"]
    add_rate = metrics["add_to_cart_rate"]
    drr = metrics["drr"]
    roas = metrics["roas"]

    if (raw.impressions or 0) >= 1000 and isinstance(ctr, Decimal) and ctr < Decimal("0.01"):
        findings.append(
            finding(
                "high_impressions_low_ctr",
                "曝光充足，但点击吸引力偏低",
                "主图、标题相关性、价格竞争力或关键词匹配可能需要复核。",
                {"impressions": raw.impressions, "ctr": str(ctr)},
                "按商品与搜索簇拆分 CTR，优先检查高曝光低点击组合。",
                "不要只凭汇总指标改出价；先排除展示位置和数据延迟。",
            )
        )
    if (raw.clicks or 0) >= 100 and isinstance(add_rate, Decimal) and add_rate < Decimal("0.05"):
        findings.append(
            finding(
                "high_clicks_low_cart",
                "点击较多，但加购承接不足",
                "详情页、评分评论、实际价格或广告预期一致性可能存在问题。",
                {"clicks": raw.clicks, "add_to_cart_rate": str(add_rate)},
                "核对商品页首屏、评价、尺码/变体和到手价。",
                "商品属性差异可能造成错误归因。",
            )
        )
    if (
        (raw.add_to_cart or 0) >= 20
        and isinstance(conversion, Decimal)
        and conversion < Decimal("0.03")
    ):
        findings.append(
            finding(
                "high_cart_low_orders",
                "加购存在，但订单转化偏低",
                "最终价格、配送时效、竞品或库存可能影响结算。",
                {"add_to_cart": raw.add_to_cart, "conversion_rate": str(conversion)},
                "对比地区配送承诺、库存和最终优惠后的成交差异。",
                "加购与订单回补时间不同，建议等待数据稳定。",
                severity="critical",
            )
        )
    if isinstance(drr, Decimal) and drr > context.target_drr:
        findings.append(
            finding(
                "drr_above_threshold",
                "DRR 高于配置阈值",
                "广告花费占广告归因收入比例偏高。",
                {"drr": str(drr), "target_drr": str(context.target_drr)},
                "检查无订单搜索簇和低 ROAS 活动，人工决定是否降低强度。",
                "归因窗口未闭合时 DRR 可能暂时偏高；系统不会自动调整。",
                "high" if (raw.orders or 0) >= 20 else "medium",
                "critical",
            )
        )
    if isinstance(roas, Decimal) and roas < context.target_roas:
        findings.append(
            finding(
                "roas_below_threshold",
                "ROAS 低于配置阈值",
                "广告归因收入相对花费不足。",
                {"roas": str(roas), "target_roas": str(context.target_roas)},
                "按活动和搜索簇拆分 ROAS，人工复核低效消耗。",
                "归因收入可能延迟回补，不应在窗口未闭合时自动停投。",
                severity="critical",
            )
        )

    if context.previous:
        previous = calculate_metrics(context.previous)
        current_cpc, previous_cpc = metrics["cpc"], previous["cpc"]
        if (
            isinstance(current_cpc, Decimal)
            and isinstance(previous_cpc, Decimal)
            and current_cpc > previous_cpc * Decimal("1.2")
            and (raw.orders or 0) <= (context.previous.orders or 0)
        ):
            findings.append(
                finding(
                    "cpc_up_orders_flat",
                    "CPC 上升，但订单没有增长",
                    "流量成本上升未带来同步订单增量。",
                    {
                        "current_cpc": str(current_cpc),
                        "previous_cpc": str(previous_cpc),
                        "current_orders": raw.orders,
                        "previous_orders": context.previous.orders,
                    },
                    "检查高价搜索簇、广告位置与商品转化承接。",
                    "订单归因存在延迟，需使用完整对比周期。",
                )
            )

    if context.zero_order_cluster_spend is not None and context.zero_order_cluster_spend >= Decimal(
        "1000"
    ):
        findings.append(
            finding(
                "cluster_spend_no_orders",
                "搜索词簇消耗较高但没有订单",
                "单个搜索簇已达到消耗阈值且订单为零。",
                {"spend": str(context.zero_order_cluster_spend), "orders": 0},
                "人工检查搜索意图、减词候选和商品相关性。",
                "不要在样本过小或订单回补前自动加减词。",
                severity="critical",
            )
        )
    if (
        context.budget_spent_ratio is not None
        and context.day_elapsed_ratio is not None
        and context.budget_spent_ratio >= Decimal("0.8")
        and context.day_elapsed_ratio <= Decimal("0.5")
    ):
        findings.append(
            finding(
                "budget_exhausting_early",
                "预算可能过早耗尽",
                "半天以前已消耗至少 80% 的可用日预算。",
                {
                    "budget_spent_ratio": str(context.budget_spent_ratio),
                    "day_elapsed_ratio": str(context.day_elapsed_ratio),
                },
                "检查分时消耗与高价流量，人工决定预算或强度。",
                "预算口径因活动类型而异；系统不会自动充值。",
                severity="critical",
            )
        )
    if (
        (raw.clicks or 0) > 0
        and (raw.orders or 0) == 0
        and (context.hours_without_order or 0) >= 72
    ):
        findings.append(
            finding(
                "clicks_long_without_sales",
                "活动有点击但长时间没有成交",
                "连续至少 72 小时存在点击且没有广告归因订单。",
                {"clicks": raw.clicks, "hours_without_order": context.hours_without_order},
                "检查商品可售、价格、配送、评价与流量相关性。",
                "归因延迟可能改变结论，建议等待窗口闭合。",
                severity="critical",
            )
        )
    if (context.organic_rank_delta or 0) >= 5:
        findings.append(
            finding(
                "organic_rank_up_review_ad_strength",
                "自然排名上升，可评估降低部分广告强度",
                "排名观察显示自然位置持续改善。",
                {"organic_rank_improvement": context.organic_rank_delta},
                "做小范围人工对照实验，观察自然流量与总订单。",
                "排名受地区和个性化影响，不应一次性大幅降投。",
                severity="info",
            )
        )
    if (
        (context.organic_rank_delta or 0) <= -5
        and context.sponsored_impressions_delta is not None
        and context.sponsored_impressions_delta <= Decimal("-0.2")
    ):
        findings.append(
            finding(
                "organic_and_paid_visibility_down",
                "自然排名下降且推广曝光减少",
                "自然和付费可见度同时走弱。",
                {
                    "organic_rank_delta": context.organic_rank_delta,
                    "sponsored_impressions_delta": str(context.sponsored_impressions_delta),
                },
                "检查预算、活动状态、库存和内容变更。",
                "公开排名只能代表配置地区与观察环境。",
                severity="critical",
            )
        )
    if (
        context.price_change is not None
        and abs(context.price_change) >= Decimal("0.05")
        and context.conversion_change is not None
        and context.conversion_change <= Decimal("-0.2")
    ):
        findings.append(
            finding(
                "conversion_worse_after_price_change",
                "价格变化后转化明显恶化",
                "价格调整窗口与至少 20% 的转化下降同时出现。",
                {
                    "price_change": str(context.price_change),
                    "conversion_change": str(context.conversion_change),
                },
                "对比调整前后同周期，并控制活动、库存和配送变化。",
                "相关性不代表因果关系，需人工实验确认。",
                severity="critical",
            )
        )
    return findings
