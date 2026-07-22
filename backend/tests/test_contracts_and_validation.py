from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.services.wildberries.client import WBAPIError
from app.services.wildberries.contract_capture import (
    anonymize_fixture,
    sanitize_payload,
    schema_fingerprint,
)
from app.services.wildberries.contracts import CampaignGroupsResponse, CampaignStatsResponse
from app.services.wildberries.validation import _error_status, validate_credentials


def test_core_contracts_require_business_identifiers() -> None:
    with pytest.raises(ValidationError):
        CampaignGroupsResponse.model_validate({"adverts": []})
    with pytest.raises(ValidationError):
        CampaignStatsResponse.model_validate({"days": []})
    valid = CampaignStatsResponse.model_validate(
        {"advertId": 10, "days": [{"date": "2026-07-21", "apps": []}]}
    )
    assert valid.advert_id == 10


def test_contract_capture_redacts_and_has_value_independent_schema_hash() -> None:
    first = {"Authorization": "secret", "sid": "seller", "advertId": 1, "items": [{"nmId": 2}]}
    second = {"Authorization": "other", "sid": "other", "advertId": 9, "items": [{"nmId": 8}]}
    sanitized = sanitize_payload(first)
    assert sanitized["Authorization"] == "[REDACTED]"
    assert sanitized["sid"] == "[REDACTED]"
    assert schema_fingerprint(first) == schema_fingerprint(second)
    fixture = anonymize_fixture(first)
    assert fixture["advertId"] != 1 and fixture["items"][0]["nmId"] != 2


@pytest.mark.asyncio
async def test_unconfigured_credentials_are_reported_without_network() -> None:
    report = await validate_credentials(settings=Settings())
    assert not report.promotion_access and not report.analytics_access and not report.account_access
    assert {item.status for item in report.tested_endpoints} == {"not_configured"}
    assert all(value is None for value in report.token_masks.values())


def test_permission_and_transport_errors_have_distinct_states() -> None:
    assert _error_status(WBAPIError("x", status_code=401))[0] == "invalid_token"
    assert _error_status(WBAPIError("x", status_code=403))[0] == "permission_denied"
    assert _error_status(WBAPIError("x", status_code=404))[0] == "not_found"
    assert _error_status(WBAPIError("x", status_code=429))[0] == "rate_limited"
    assert _error_status(WBAPIError("x", error_kind="timeout"))[0] == "timeout"
