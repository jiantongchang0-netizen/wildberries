from __future__ import annotations

import argparse
import asyncio
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.services.wildberries.client import WBAPIContractError, WBAPIError, WildberriesClient
from app.services.wildberries.contract_capture import (
    anonymize_fixture,
    sanitize_payload,
    schema_fingerprint,
)

PROMOTION_ENDPOINTS = {
    "promotion-ping",
    "seller-info",
    "campaign-groups",
    "campaign-details",
    "campaign-stats",
    "balance",
    "budget",
    "cost-history",
    "daily-search-clusters",
}


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Capture a sanitized WB API response contract")
    parser.add_argument(
        "--endpoint",
        required=True,
        choices=sorted(PROMOTION_ENDPOINTS | {"analytics-ping", "sales-funnel", "sales-history"}),
    )
    parser.add_argument("--campaign-id", type=int, action="append", default=[])
    parser.add_argument("--nm-id", type=int, action="append", default=[])
    parser.add_argument("--date-from", type=date.fromisoformat)
    parser.add_argument("--date-to", type=date.fromisoformat)
    parser.add_argument("--output-dir", type=Path, default=Path("var/wb-contracts"))
    parser.add_argument("--anonymous-fixture", action="store_true")
    return parser.parse_args()


def _range(args: argparse.Namespace) -> tuple[date, date]:
    end = args.date_to or datetime.now(UTC).date()
    start = args.date_from or end - timedelta(days=6)
    if start > end:
        raise ValueError("date-from must not be after date-to")
    return start, end


async def _call(client: WildberriesClient, args: argparse.Namespace) -> None:
    start, end = _range(args)
    if args.endpoint == "promotion-ping":
        await client.ping()
    elif args.endpoint == "analytics-ping":
        await client.analytics_ping()
    elif args.endpoint == "seller-info":
        await client.seller_info()
    elif args.endpoint == "campaign-groups":
        await client.campaign_groups()
    elif args.endpoint == "campaign-details":
        if not args.campaign_id:
            raise ValueError("campaign-details requires --campaign-id")
        await client.campaigns(ids=args.campaign_id)
    elif args.endpoint == "campaign-stats":
        if not args.campaign_id:
            raise ValueError("campaign-stats requires --campaign-id")
        if (end - start).days >= 31:
            raise ValueError("campaign-stats accepts at most 31 inclusive days")
        await client.campaign_stats(args.campaign_id, start, end)
    elif args.endpoint == "balance":
        await client.balance()
    elif args.endpoint == "budget":
        if len(args.campaign_id) != 1:
            raise ValueError("budget requires exactly one --campaign-id")
        await client.budget(args.campaign_id[0])
    elif args.endpoint == "cost-history":
        if (end - start).days >= 31:
            raise ValueError("cost-history accepts at most 31 inclusive days")
        await client.cost_history(start, end)
    elif args.endpoint == "daily-search-clusters":
        if len(args.campaign_id) != 1 or len(args.nm_id) != 1:
            raise ValueError("daily-search-clusters requires one --campaign-id and one --nm-id")
        await client.daily_search_clusters(
            {
                "from": start.isoformat(),
                "to": end.isoformat(),
                "items": [{"advertId": args.campaign_id[0], "nmId": args.nm_id[0]}],
            }
        )
    elif args.endpoint == "sales-funnel":
        await client.sales_funnel(
            {
                "selectedPeriod": {"start": start.isoformat(), "end": end.isoformat()},
                "nmIds": args.nm_id,
                "skipDeletedNm": True,
                "limit": 50,
                "offset": 0,
            }
        )
    elif args.endpoint == "sales-history":
        if not args.nm_id:
            raise ValueError("sales-history requires --nm-id")
        if (end - start).days >= 7:
            raise ValueError("sales-history accepts at most 7 inclusive days")
        await client.sales_funnel_history(
            {
                "selectedPeriod": {"start": start.isoformat(), "end": end.isoformat()},
                "nmIds": args.nm_id[:20],
                "skipDeletedNm": True,
                "aggregationLevel": "day",
            }
        )


def _write_capture(args: argparse.Namespace, response: dict[str, Any]) -> Path:
    raw = response.get("data")
    sanitized = sanitize_payload(raw, endpoint=response["endpoint"])
    captured_at = datetime.now(UTC)
    record = {
        "captured_at": captured_at.isoformat(),
        "endpoint": response["endpoint"],
        "requested_endpoint": args.endpoint,
        "date_from": args.date_from.isoformat() if args.date_from else None,
        "date_to": args.date_to.isoformat() if args.date_to else None,
        "http_status": response.get("http_status"),
        "duration_ms": response.get("duration_ms"),
        "schema_hash": schema_fingerprint(sanitized),
        "contract_status": response.get("contract_status", "valid"),
        "error_code": response.get("error_code"),
        "response": sanitized,
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    stamp = captured_at.strftime("%Y%m%dT%H%M%SZ")
    path = args.output_dir / f"{stamp}-{args.endpoint}.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.anonymous_fixture:
        fixture = args.output_dir / f"{stamp}-{args.endpoint}.fixture.json"
        fixture.write_text(
            json.dumps(anonymize_fixture(record), ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return path


async def _run(args: argparse.Namespace) -> tuple[Path, bool]:
    settings = get_settings()
    if args.endpoint == "seller-info":
        token = (
            settings.wb_promotion_api_token
            or settings.wb_analytics_api_token
            or settings.wb_api_token
        )
    elif args.endpoint in PROMOTION_ENDPOINTS:
        token = settings.wb_promotion_api_token or settings.wb_api_token
    else:
        token = settings.wb_analytics_api_token or settings.wb_api_token
    if not token:
        raise ValueError("The required WB API token is not configured in the local environment")
    async with WildberriesClient(token, settings=settings) as client:
        try:
            await _call(client, args)
        except WBAPIError as exc:
            if client.last_response is None:
                raise
            client.last_response["contract_status"] = "invalid"
            client.last_response["error_code"] = (
                "response_contract_invalid"
                if isinstance(exc, WBAPIContractError)
                else f"http_{exc.status_code or 'unknown'}"
            )
            return _write_capture(args, client.last_response), False
        if client.last_response is None:
            raise WBAPIError("No response metadata was captured", endpoint=args.endpoint)
        return _write_capture(args, client.last_response), True


def main() -> int:
    try:
        path, valid = asyncio.run(_run(_arguments()))
    except (ValueError, WBAPIError) as exc:
        print(f"Contract capture failed safely: {exc}")
        return 2
    print(f"Sanitized contract capture: {path.resolve()}")
    if not valid:
        print("The response was captured, but its current explicit contract did not validate")
    return 0 if valid else 2


if __name__ == "__main__":
    raise SystemExit(main())
