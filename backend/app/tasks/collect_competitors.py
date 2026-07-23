from __future__ import annotations

import argparse
import asyncio
import json
from datetime import UTC, datetime

from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import CompetitorMonitoringConfig, Product
from app.services.competitor.collection import (
    ActiveCollectionJobError,
    create_collection_job,
    due_monitoring_configs,
    execute_collection_job,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run conservative competitor public collections")
    parser.add_argument("--due-only", action="store_true", help="Select only due scheduled configs")
    parser.add_argument("--product-id", type=int, help="Select one competitor product")
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the selection without network access"
    )
    return parser


def selected_product_ids(*, due_only: bool, product_id: int | None) -> list[int]:
    with SessionLocal() as db:
        if product_id is not None:
            product = db.get(Product, product_id)
            return (
                [product.id]
                if product is not None and product.ownership_type == "competitor"
                else []
            )
        if due_only:
            return [config.product_id for config in due_monitoring_configs(db)]
        return list(
            db.scalars(
                select(CompetitorMonitoringConfig.product_id)
                .where(
                    CompetitorMonitoringConfig.enabled.is_(True),
                    CompetitorMonitoringConfig.auto_paused.is_(False),
                )
                .order_by(CompetitorMonitoringConfig.product_id)
            ).all()
        )


def main() -> int:
    args = build_parser().parse_args()
    settings = get_settings()
    product_ids = selected_product_ids(due_only=args.due_only, product_id=args.product_id)
    if args.dry_run:
        print(
            json.dumps(
                {
                    "dry_run": True,
                    "selected_at": datetime.now(UTC).isoformat(),
                    "public_collection_enabled": settings.public_collection_enabled,
                    "product_ids": product_ids,
                },
                ensure_ascii=False,
            )
        )
        return 0
    if not settings.public_collection_enabled:
        print("Public collection is disabled; no network request was made.")
        return 2
    job_ids: list[int] = []
    with SessionLocal() as db:
        for selected_id in product_ids:
            try:
                job_ids.append(create_collection_job(db, selected_id, job_type="scheduled").id)
            except ActiveCollectionJobError:
                continue
        db.commit()
    for job_id in job_ids:
        asyncio.run(execute_collection_job(job_id, SessionLocal, settings=settings))
    print(json.dumps({"job_ids": job_ids}, ensure_ascii=False))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
