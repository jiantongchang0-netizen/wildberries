from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections import defaultdict
from datetime import date
from typing import Any
from urllib.parse import urlsplit

import httpx
from pydantic import TypeAdapter, ValidationError

from app.core.config import Settings, get_settings
from app.services.wildberries.contracts import (
    BalanceResponse,
    BudgetResponse,
    CampaignDetail,
    CampaignDetailsResponse,
    CampaignGroupsResponse,
    CampaignStatsResponse,
    CostHistoryRecord,
    DailyClustersResponse,
    FunnelHistoryProduct,
    FunnelResponse,
    PingResponse,
    SellerInfoResponse,
)
from app.services.wildberries.endpoints import (
    ACCOUNT_BALANCE,
    ALLOWED_API_HOSTS,
    ANALYTICS_PING,
    CAMPAIGN_BUDGET,
    CAMPAIGN_DETAILS,
    CAMPAIGN_LIST,
    CAMPAIGN_STATS,
    COST_HISTORY,
    DAILY_SEARCH_CLUSTER_STATS,
    PING,
    SALES_FUNNEL,
    SALES_FUNNEL_HISTORY,
    SELLER_INFO,
    Endpoint,
)

logger = logging.getLogger("wildberries.client")


class WBAPIError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        endpoint: str = "",
        error_kind: str = "api_error",
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.endpoint = endpoint
        self.error_kind = error_kind


class WBAPIContractError(WBAPIError):
    pass


class EndpointRateLimiter:
    def __init__(self) -> None:
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._next_allowed: defaultdict[str, float] = defaultdict(float)

    async def wait(self, endpoint: Endpoint) -> None:
        async with self._locks[endpoint.name]:
            delay = self._next_allowed[endpoint.name] - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
            self._next_allowed[endpoint.name] = time.monotonic() + endpoint.min_interval_seconds


class WildberriesClient:
    def __init__(
        self,
        token: str,
        *,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not token:
            raise ValueError("Wildberries API Token is required")
        self.settings = settings or get_settings()
        self._token = token
        self._limiter = EndpointRateLimiter()
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.settings.request_timeout_seconds),
            transport=transport,
            follow_redirects=False,
            headers={"Authorization": token, "User-Agent": "WB-Ad-Intelligence/0.1"},
        )
        self.last_response: dict[str, Any] | None = None

    async def __aenter__(self) -> WildberriesClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    async def close(self) -> None:
        await self._client.aclose()

    async def request(
        self,
        endpoint: Endpoint,
        *,
        params: dict[str, Any] | None = None,
        json: Any = None,
        expected: str = "any",
    ) -> Any:
        host = urlsplit(endpoint.base_url).hostname
        if host not in ALLOWED_API_HOSTS:
            raise WBAPIError("Outbound host is not allowlisted", endpoint=endpoint.name)
        request_id = str(uuid.uuid4())
        last_error: Exception | None = None
        for attempt in range(1, 4):
            await self._limiter.wait(endpoint)
            started = time.perf_counter()
            try:
                response = await self._client.request(
                    endpoint.method,
                    endpoint.base_url + endpoint.path,
                    params=params,
                    json=json,
                    headers={"X-Request-ID": request_id},
                )
            except httpx.RequestError as exc:
                last_error = exc
                if attempt < 3:
                    await asyncio.sleep(2 ** (attempt - 1))
                    continue
                raise WBAPIError(
                    "Wildberries API connection failed",
                    endpoint=endpoint.name,
                    error_kind="timeout"
                    if isinstance(exc, httpx.TimeoutException)
                    else "connection_error",
                ) from exc
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            logger.info(
                "wb_request",
                extra={
                    "request_id": request_id,
                    "endpoint": endpoint.name,
                    "status": response.status_code,
                    "duration_ms": duration_ms,
                    "attempt": attempt,
                },
            )
            if len(response.content) > self.settings.external_response_max_bytes:
                raise WBAPIError(
                    "Wildberries API response exceeded size limit", endpoint=endpoint.name
                )
            try:
                data = response.json()
            except ValueError:
                data = None
            self.last_response = {
                "endpoint": endpoint.name,
                "http_status": response.status_code,
                "duration_ms": duration_ms,
                "data": data,
            }
            if response.status_code == 429:
                retry_after = _retry_after(response.headers.get("Retry-After"), attempt)
                last_error = WBAPIError(
                    "Wildberries API rate limit reached", status_code=429, endpoint=endpoint.name
                )
                if attempt < 3:
                    await asyncio.sleep(retry_after)
                    continue
                raise last_error
            if response.status_code in {500, 502, 503, 504} and attempt < 3:
                await asyncio.sleep(2 ** (attempt - 1))
                continue
            if response.status_code >= 400:
                raise WBAPIError(
                    f"Wildberries API returned HTTP {response.status_code}",
                    status_code=response.status_code,
                    endpoint=endpoint.name,
                )
            try:
                if data is None:
                    raise ValueError("Response was not valid JSON")
                if expected == "object":
                    return TypeAdapter(dict[str, Any]).validate_python(data)
                if expected == "array":
                    return TypeAdapter(list[Any]).validate_python(data)
                return data
            except (ValueError, ValidationError) as exc:
                raise WBAPIContractError(
                    "Wildberries API response structure changed or is invalid",
                    endpoint=endpoint.name,
                ) from exc
        raise WBAPIError("Wildberries API request failed", endpoint=endpoint.name) from last_error

    async def _model(self, endpoint: Endpoint, model: type, **kwargs: Any) -> Any:
        data = await self.request(endpoint, **kwargs)
        try:
            return TypeAdapter(model).validate_python(data)
        except ValidationError as exc:
            raise WBAPIContractError(
                "Wildberries API response failed its explicit field contract",
                endpoint=endpoint.name,
            ) from exc

    async def ping(self) -> PingResponse:
        return await self._model(PING, PingResponse)

    async def analytics_ping(self) -> PingResponse:
        return await self._model(ANALYTICS_PING, PingResponse)

    async def seller_info(self) -> SellerInfoResponse:
        return await self._model(SELLER_INFO, SellerInfoResponse)

    async def campaign_groups(self) -> CampaignGroupsResponse:
        return await self._model(CAMPAIGN_LIST, CampaignGroupsResponse)

    async def campaigns(
        self, *, ids: list[int] | None = None, statuses: list[int] | None = None
    ) -> list[CampaignDetail]:
        params = {}
        if ids:
            if len(ids) > 50:
                raise ValueError("Official API accepts at most 50 campaign IDs")
            params["ids"] = ",".join(map(str, ids))
        if statuses:
            params["statuses"] = ",".join(map(str, statuses))
        response: CampaignDetailsResponse = await self._model(
            CAMPAIGN_DETAILS, CampaignDetailsResponse, params=params
        )
        return response.adverts

    async def budget(self, campaign_id: int) -> BudgetResponse:
        return await self._model(CAMPAIGN_BUDGET, BudgetResponse, params={"id": campaign_id})

    async def balance(self) -> BalanceResponse:
        return await self._model(ACCOUNT_BALANCE, BalanceResponse)

    async def cost_history(self, date_from: date, date_to: date) -> list[CostHistoryRecord]:
        data = await self.request(
            COST_HISTORY,
            params={"from": date_from.isoformat(), "to": date_to.isoformat()},
        )
        return TypeAdapter(list[CostHistoryRecord]).validate_python(data)

    async def campaign_stats(
        self, campaign_ids: list[int], date_from: date, date_to: date
    ) -> list[CampaignStatsResponse]:
        if not campaign_ids or len(campaign_ids) > 50:
            raise ValueError("Official API accepts between 1 and 50 campaign IDs")
        data = await self.request(
            CAMPAIGN_STATS,
            params={
                "ids": ",".join(map(str, campaign_ids)),
                "beginDate": date_from.isoformat(),
                "endDate": date_to.isoformat(),
            },
        )
        try:
            return TypeAdapter(list[CampaignStatsResponse]).validate_python(data)
        except ValidationError as exc:
            raise WBAPIContractError(
                "Wildberries campaign statistics failed its explicit field contract",
                endpoint=CAMPAIGN_STATS.name,
            ) from exc

    async def daily_search_clusters(self, payload: dict[str, Any]) -> DailyClustersResponse:
        return await self._model(DAILY_SEARCH_CLUSTER_STATS, DailyClustersResponse, json=payload)

    async def sales_funnel(self, payload: dict[str, Any]) -> FunnelResponse:
        return await self._model(SALES_FUNNEL, FunnelResponse, json=payload)

    async def sales_funnel_history(self, payload: dict[str, Any]) -> list[FunnelHistoryProduct]:
        data = await self.request(SALES_FUNNEL_HISTORY, json=payload)
        try:
            return TypeAdapter(list[FunnelHistoryProduct]).validate_python(data)
        except ValidationError as exc:
            raise WBAPIContractError(
                "Wildberries sales funnel history failed its explicit field contract",
                endpoint=SALES_FUNNEL_HISTORY.name,
            ) from exc


def _retry_after(value: str | None, attempt: int) -> float:
    if value:
        try:
            return min(max(float(value), 0.0), 120.0)
        except ValueError:
            pass
    return min(2 ** (attempt - 1), 20)
