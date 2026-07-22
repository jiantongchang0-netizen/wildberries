from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Endpoint:
    name: str
    method: str
    base_url: str
    path: str
    min_interval_seconds: float
    max_window_days: int | None = None


ADVERT_BASE = "https://advert-api.wildberries.ru"
ANALYTICS_BASE = "https://seller-analytics-api.wildberries.ru"
COMMON_BASE = "https://common-api.wildberries.ru"

PING = Endpoint("promotion_ping", "GET", ADVERT_BASE, "/ping", 10.0)
ANALYTICS_PING = Endpoint("analytics_ping", "GET", ANALYTICS_BASE, "/ping", 10.0)
SELLER_INFO = Endpoint("seller_info", "GET", COMMON_BASE, "/api/v1/seller-info", 60.0)
CAMPAIGN_LIST = Endpoint("campaign_list", "GET", ADVERT_BASE, "/adv/v1/promotion/count", 0.2)
CAMPAIGN_DETAILS = Endpoint("campaign_details", "GET", ADVERT_BASE, "/api/advert/v2/adverts", 0.2)
CAMPAIGN_BUDGET = Endpoint("campaign_budget", "GET", ADVERT_BASE, "/adv/v1/budget", 0.25)
ACCOUNT_BALANCE = Endpoint("account_balance", "GET", ADVERT_BASE, "/adv/v1/balance", 1.0)
COST_HISTORY = Endpoint("cost_history", "GET", ADVERT_BASE, "/adv/v1/upd", 1.0, 31)
CAMPAIGN_STATS = Endpoint("campaign_stats", "GET", ADVERT_BASE, "/adv/v3/fullstats", 20.0, 31)
SEARCH_CLUSTER_STATS = Endpoint(
    "search_cluster_stats", "POST", ADVERT_BASE, "/adv/v0/normquery/stats", 6.0
)
DAILY_SEARCH_CLUSTER_STATS = Endpoint(
    "daily_search_cluster_stats", "POST", ADVERT_BASE, "/adv/v1/normquery/stats", 6.0
)
SALES_FUNNEL = Endpoint(
    "sales_funnel", "POST", ANALYTICS_BASE, "/api/analytics/v3/sales-funnel/products", 20.0, 365
)
SALES_FUNNEL_HISTORY = Endpoint(
    "sales_funnel_history",
    "POST",
    ANALYTICS_BASE,
    "/api/analytics/v3/sales-funnel/products/history",
    20.0,
    7,
)

READ_ONLY_ENDPOINTS = {
    endpoint.name: endpoint
    for endpoint in (
        PING,
        ANALYTICS_PING,
        SELLER_INFO,
        CAMPAIGN_LIST,
        CAMPAIGN_DETAILS,
        CAMPAIGN_BUDGET,
        ACCOUNT_BALANCE,
        COST_HISTORY,
        CAMPAIGN_STATS,
        SEARCH_CLUSTER_STATS,
        DAILY_SEARCH_CLUSTER_STATS,
        SALES_FUNNEL,
        SALES_FUNNEL_HISTORY,
    )
}
ALLOWED_API_HOSTS = {
    "advert-api.wildberries.ru",
    "seller-analytics-api.wildberries.ru",
    "common-api.wildberries.ru",
}
