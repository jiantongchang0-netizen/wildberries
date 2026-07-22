from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings
from app.core.security import mask_secret
from app.services.wildberries.client import WBAPIContractError, WBAPIError, WildberriesClient


class EndpointValidation(BaseModel):
    endpoint: str
    category: Literal["promotion", "analytics", "account"]
    permission: bool | None
    status: Literal[
        "accessible",
        "invalid_token",
        "permission_denied",
        "not_found",
        "rate_limited",
        "timeout",
        "contract_error",
        "connection_error",
        "not_configured",
    ]
    http_status: int | None = None
    duration_ms: int
    error_code: str | None = None


class CredentialValidationReport(BaseModel):
    validated_at: datetime
    promotion_access: bool
    analytics_access: bool
    account_access: bool
    rate_limit_detected: bool
    token_masks: dict[str, str | None]
    tested_endpoints: list[EndpointValidation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def _error_status(exc: WBAPIError) -> tuple[str, bool | None, str]:
    if isinstance(exc, WBAPIContractError):
        return "contract_error", None, "response_contract_invalid"
    if exc.status_code == 401:
        return "invalid_token", False, "http_401"
    if exc.status_code == 403:
        return "permission_denied", False, "http_403"
    if exc.status_code == 404:
        return "not_found", False, "http_404"
    if exc.status_code == 429:
        return "rate_limited", None, "http_429"
    if exc.error_kind == "timeout":
        return "timeout", None, "timeout"
    if exc.status_code is None:
        return "connection_error", None, "connection_or_timeout"
    return "connection_error", None, f"http_{exc.status_code}"


async def _probe(token: str, category: str, settings: Settings) -> EndpointValidation:
    started = time.perf_counter()
    endpoint = f"{category}_ping" if category != "account" else "seller_info"
    try:
        async with WildberriesClient(token, settings=settings) as client:
            if category == "promotion":
                await client.ping()
            elif category == "analytics":
                await client.analytics_ping()
            else:
                await client.seller_info()
        return EndpointValidation(
            endpoint=endpoint,
            category=category,
            permission=True,
            status="accessible",
            http_status=200,
            duration_ms=int((time.perf_counter() - started) * 1000),
        )
    except WBAPIError as exc:
        state, permission, code = _error_status(exc)
        return EndpointValidation(
            endpoint=endpoint,
            category=category,
            permission=permission,
            status=state,
            http_status=exc.status_code,
            duration_ms=int((time.perf_counter() - started) * 1000),
            error_code=code,
        )


async def validate_credentials(
    *,
    promotion_token: str = "",
    analytics_token: str = "",
    unified_token: str = "",
    settings: Settings | None = None,
) -> CredentialValidationReport:
    current = settings or get_settings()
    promotion = promotion_token or unified_token
    analytics = analytics_token or unified_token
    results: list[EndpointValidation] = []
    warnings: list[str] = []
    for category, token in (
        ("promotion", promotion),
        ("analytics", analytics),
    ):
        if token:
            results.append(await _probe(token, category, current))
        else:
            results.append(
                EndpointValidation(
                    endpoint=f"{category}_ping" if category != "account" else "seller_info",
                    category=category,
                    permission=False,
                    status="not_configured",
                    duration_ms=0,
                    error_code="token_not_configured",
                )
            )
    account_result: EndpointValidation | None = None
    account_tokens = list(dict.fromkeys(token for token in (promotion, analytics) if token))
    for token in account_tokens:
        account_result = await _probe(token, "account", current)
        if account_result.permission is True:
            break
    if account_result is None:
        account_result = EndpointValidation(
            endpoint="seller_info",
            category="account",
            permission=False,
            status="not_configured",
            duration_ms=0,
            error_code="token_not_configured",
        )
    results.append(account_result)
    if not promotion_token and unified_token:
        warnings.append("Promotion validation used the unified WB_API_TOKEN fallback")
    if not analytics_token and unified_token:
        warnings.append("Analytics validation used the unified WB_API_TOKEN fallback")
    by_category = {result.category: result for result in results}
    return CredentialValidationReport(
        validated_at=datetime.now(UTC),
        promotion_access=by_category["promotion"].permission is True,
        analytics_access=by_category["analytics"].permission is True,
        account_access=by_category["account"].permission is True,
        rate_limit_detected=any(result.http_status == 429 for result in results),
        token_masks={
            "promotion": mask_secret(promotion_token),
            "analytics": mask_secret(analytics_token),
            "unified": mask_secret(unified_token),
        },
        tested_endpoints=results,
        warnings=warnings,
    )
