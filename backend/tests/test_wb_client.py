from unittest.mock import AsyncMock

import httpx
import pytest

from app.core.config import Settings
from app.services.wildberries.client import WBAPIContractError, WBAPIError, WildberriesClient
from app.services.wildberries.endpoints import ADVERT_BASE, Endpoint


@pytest.mark.asyncio
async def test_429_uses_retry_and_recovers(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": "0"}, json={"error": "rate"})
        return httpx.Response(200, json={"ok": True})

    monkeypatch.setattr("app.services.wildberries.client.asyncio.sleep", AsyncMock())
    endpoint = Endpoint("test", "GET", ADVERT_BASE, "/test", 0)
    async with WildberriesClient(
        "test-token", settings=Settings(), transport=httpx.MockTransport(handler)
    ) as client:
        assert await client.request(endpoint, expected="object") == {"ok": True}
    assert calls == 2


@pytest.mark.asyncio
async def test_response_contract_change_is_reported() -> None:
    endpoint = Endpoint("test", "GET", ADVERT_BASE, "/test", 0)
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=[]))
    async with WildberriesClient("test-token", settings=Settings(), transport=transport) as client:
        with pytest.raises(WBAPIContractError):
            await client.request(endpoint, expected="object")


@pytest.mark.asyncio
async def test_timeout_has_distinct_error_kind(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("simulated", request=request)

    monkeypatch.setattr("app.services.wildberries.client.asyncio.sleep", AsyncMock())
    endpoint = Endpoint("test", "GET", ADVERT_BASE, "/test", 0)
    async with WildberriesClient(
        "test-token", settings=Settings(), transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(WBAPIError) as exc:
            await client.request(endpoint)
    assert exc.value.error_kind == "timeout"
