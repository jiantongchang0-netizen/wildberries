from __future__ import annotations

import argparse
import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import get_settings
from app.core.security import decrypt_token
from app.db.session import SessionLocal
from app.models import SellerAccount
from app.services.wildberries.validation import CredentialValidationReport, validate_credentials


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate minimum read-only WB API permissions")
    parser.add_argument("--account-id", type=int, help="Encrypted SellerAccount ID")
    parser.add_argument("--output-dir", type=Path, default=Path("var/wb-validation"))
    return parser.parse_args()


def _account_token(account_id: int) -> tuple[str, str]:
    settings = get_settings()
    with SessionLocal() as db:
        account = db.get(SellerAccount, account_id)
        if account is None:
            raise ValueError("Seller account was not found")
        return decrypt_token(account.token_reference, settings), account.token_category


def _save(report: CredentialValidationReport, output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = output_dir / f"wb-credential-validation-{stamp}.json"
    path.write_text(
        json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path


async def _run(args: argparse.Namespace) -> tuple[CredentialValidationReport, Path]:
    settings = get_settings()
    promotion = settings.wb_promotion_api_token
    analytics = settings.wb_analytics_api_token
    unified = settings.wb_api_token
    if args.account_id:
        token, category = _account_token(args.account_id)
        promotion = token if category == "promotion" else ""
        analytics = token if category == "analytics" else ""
        unified = token if category not in {"promotion", "analytics"} else ""
    report = await validate_credentials(
        promotion_token=promotion,
        analytics_token=analytics,
        unified_token=unified,
        settings=settings,
    )
    return report, _save(report, args.output_dir)


def main() -> int:
    try:
        report, path = asyncio.run(_run(_arguments()))
    except ValueError as exc:
        print(f"Validation configuration error: {exc}")
        return 2
    print(f"Sanitized validation report: {path.resolve()}")
    print(
        "Permissions: "
        f"promotion={report.promotion_access}, analytics={report.analytics_access}, "
        f"account={report.account_access}, rate_limited={report.rate_limit_detected}"
    )
    configured = any(item.status != "not_configured" for item in report.tested_endpoints)
    return 0 if configured else 2


if __name__ == "__main__":
    raise SystemExit(main())
