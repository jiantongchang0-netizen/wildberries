from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class WBModel(BaseModel):
    """Known WB fields are typed; undocumented additions are retained for contract capture."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)


class PingResponse(WBModel):
    timestamp: datetime = Field(validation_alias=AliasChoices("TS", "ts"))
    status: str = Field(validation_alias=AliasChoices("Status", "status"))


class SellerInfoResponse(WBModel):
    name: str
    seller_id: str = Field(validation_alias="sid")
    tax_id: str | None = Field(default=None, validation_alias="tin")
    trademark: str | None = Field(default=None, validation_alias="tradeMark")


class CampaignListItem(WBModel):
    advert_id: int = Field(validation_alias="advertId")
    change_time: datetime | None = Field(default=None, validation_alias="changeTime")


class CampaignGroup(WBModel):
    campaign_type: int = Field(validation_alias="type")
    status: int
    count: int
    advert_list: list[CampaignListItem] = Field(default_factory=list)


class CampaignGroupsResponse(WBModel):
    adverts: list[CampaignGroup] = Field(default_factory=list)
    all: int


class CampaignSubject(WBModel):
    id: int | None = None
    name: str | None = None


class CampaignNMSetting(WBModel):
    nm_id: int = Field(validation_alias="nm_id")
    subject: CampaignSubject | None = None


class CampaignSettings(WBModel):
    name: str | None = None
    payment_type: str | None = None


class CampaignTimestamps(WBModel):
    created: datetime | None = None
    deleted: datetime | None = None
    started: datetime | None = None
    updated: datetime | None = None


class CampaignDetail(WBModel):
    id: int
    status: int
    bid_type: str | None = None
    nm_settings: list[CampaignNMSetting] = Field(default_factory=list)
    settings: CampaignSettings | None = None
    timestamps: CampaignTimestamps | None = None


class CampaignDetailsResponse(WBModel):
    adverts: list[CampaignDetail] = Field(default_factory=list)


class BudgetResponse(WBModel):
    cash: Decimal | None = None
    netting: Decimal | None = None
    total: Decimal


class Cashback(WBModel):
    amount: Decimal = Field(validation_alias="sum")
    percent: Decimal | None = None
    expiration_date: datetime | None = None


class BalanceResponse(WBModel):
    balance: Decimal
    net: Decimal | None = None
    bonus: Decimal | None = None
    cashbacks: list[Cashback] = Field(default_factory=list)


class CostHistoryRecord(WBModel):
    operation_number: int | None = Field(default=None, validation_alias="updNum")
    operation_time: datetime | None = Field(default=None, validation_alias="updTime")
    amount: Decimal | None = Field(default=None, validation_alias="updSum")
    advert_id: int | None = Field(default=None, validation_alias="advertId")


class StatMetrics(WBModel):
    views: int | None = None
    clicks: int | None = None
    sum: Decimal | None = None
    atbs: int | None = None
    orders: int | None = None
    sum_price: Decimal | None = None
    canceled: int | None = None
    shks: int | None = None
    ctr: Decimal | None = None
    cpc: Decimal | None = None
    cr: Decimal | None = None


class NMStat(StatMetrics):
    nm_id: int = Field(validation_alias="nmId")
    name: str | None = None


class AppStat(StatMetrics):
    app_type: int = Field(validation_alias="appType")
    nms: list[NMStat] = Field(default_factory=list)


class CampaignDayStat(StatMetrics):
    date: date | datetime
    apps: list[AppStat] = Field(default_factory=list)


class CampaignStatsResponse(StatMetrics):
    advert_id: int = Field(validation_alias="advertId")
    days: list[CampaignDayStat] = Field(default_factory=list)


class DailyClusterMetric(WBModel):
    norm_query: str = Field(validation_alias="normQuery")
    views: int | None = None
    clicks: int | None = None
    atbs: int | None = None
    orders: int | None = None
    spend: Decimal | None = None
    ctr: Decimal | None = None
    cpc: Decimal | None = None
    cpm: Decimal | None = None
    avg_pos: Decimal | None = Field(default=None, validation_alias="avgPos")
    shks: int | None = None


class DailyClusterStat(WBModel):
    date: date
    stat: DailyClusterMetric


class DailyClusterItem(WBModel):
    advert_id: int = Field(validation_alias="advertId")
    nm_id: int = Field(validation_alias="nmId")
    daily_stats: list[DailyClusterStat] = Field(default_factory=list, validation_alias="dailyStats")


class DailyClustersResponse(WBModel):
    items: list[DailyClusterItem] = Field(default_factory=list)


class FunnelProductIdentity(WBModel):
    nm_id: int = Field(validation_alias="nmId")
    title: str | None = None
    vendor_code: str | None = Field(default=None, validation_alias="vendorCode")
    brand_name: str | None = Field(default=None, validation_alias="brandName")


class FunnelPeriodMetrics(WBModel):
    open_count: int | None = Field(default=None, validation_alias="openCount")
    cart_count: int | None = Field(default=None, validation_alias="cartCount")
    order_count: int | None = Field(default=None, validation_alias="orderCount")
    order_sum: Decimal | None = Field(default=None, validation_alias="orderSum")
    buyout_count: int | None = Field(default=None, validation_alias="buyoutCount")
    buyout_sum: Decimal | None = Field(default=None, validation_alias="buyoutSum")


class FunnelStatistic(WBModel):
    selected: FunnelPeriodMetrics
    past: FunnelPeriodMetrics | None = None


class FunnelProduct(WBModel):
    product: FunnelProductIdentity
    statistic: FunnelStatistic


class FunnelData(WBModel):
    products: list[FunnelProduct] = Field(default_factory=list)


class FunnelResponse(WBModel):
    data: FunnelData


class FunnelHistoryDay(WBModel):
    date: date
    open_count: int | None = Field(default=None, validation_alias="openCount")
    cart_count: int | None = Field(default=None, validation_alias="cartCount")
    order_count: int | None = Field(default=None, validation_alias="orderCount")
    order_sum: Decimal | None = Field(default=None, validation_alias="orderSum")


class FunnelHistoryProduct(WBModel):
    product: FunnelProductIdentity
    history: list[FunnelHistoryDay] = Field(default_factory=list)
    currency: str | None = None
