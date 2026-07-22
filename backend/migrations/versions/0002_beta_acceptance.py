"""Beta validation, permission and synchronization audit fields.

Revision ID: 0002
Revises: 0001
Create Date: 2026-07-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    account_columns = {item["name"] for item in inspector.get_columns("seller_accounts")}
    account_additions = {
        "token_masked": sa.Column("token_masked", sa.String(length=80), nullable=True),
        "last_successful_cursor": sa.Column("last_successful_cursor", sa.Date(), nullable=True),
        "promotion_access": sa.Column("promotion_access", sa.Boolean(), nullable=True),
        "analytics_access": sa.Column("analytics_access", sa.Boolean(), nullable=True),
        "account_access": sa.Column("account_access", sa.Boolean(), nullable=True),
        "last_validated_at": sa.Column(
            "last_validated_at", sa.DateTime(timezone=True), nullable=True
        ),
        "validation_failure_reason": sa.Column(
            "validation_failure_reason", sa.Text(), nullable=True
        ),
    }
    if missing := [name for name in account_additions if name not in account_columns]:
        with op.batch_alter_table("seller_accounts") as batch:
            for name in missing:
                batch.add_column(account_additions[name])

    sync_columns = {item["name"] for item in inspector.get_columns("sync_jobs")}
    if "details" not in sync_columns:
        with op.batch_alter_table("sync_jobs") as batch:
            batch.add_column(sa.Column("details", sa.JSON(), nullable=True))

    stat_columns = {item["name"] for item in inspector.get_columns("campaign_daily_stats")}
    stat_additions = {
        "source_updated_at": sa.Column(
            "source_updated_at", sa.DateTime(timezone=True), nullable=True
        ),
        "first_seen_at": sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=True),
        "last_seen_at": sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        "payload_hash": sa.Column("payload_hash", sa.String(length=64), nullable=True),
        "sync_job_id": sa.Column("sync_job_id", sa.Integer(), nullable=True),
        "data_revision": sa.Column(
            "data_revision", sa.Integer(), nullable=False, server_default="1"
        ),
    }
    missing_stats = [name for name in stat_additions if name not in stat_columns]
    if missing_stats:
        with op.batch_alter_table("campaign_daily_stats") as batch:
            for name in missing_stats:
                batch.add_column(stat_additions[name])
    inspector = sa.inspect(bind)
    foreign_keys = {
        (tuple(item.get("constrained_columns") or ()), item.get("referred_table"))
        for item in inspector.get_foreign_keys("campaign_daily_stats")
    }
    indexes = {item["name"] for item in inspector.get_indexes("campaign_daily_stats")}
    with op.batch_alter_table("campaign_daily_stats") as batch:
        if (("sync_job_id",), "sync_jobs") not in foreign_keys:
            batch.create_foreign_key(
                "fk_campaign_daily_stats_sync_job", "sync_jobs", ["sync_job_id"], ["id"]
            )
        if "ix_campaign_daily_stats_payload_hash" not in indexes:
            batch.create_index("ix_campaign_daily_stats_payload_hash", ["payload_hash"])
    if "first_seen_at" in missing_stats or "last_seen_at" in missing_stats:
        op.execute(
            sa.text(
                "UPDATE campaign_daily_stats "
                "SET first_seen_at = CURRENT_TIMESTAMP, last_seen_at = CURRENT_TIMESTAMP "
                "WHERE first_seen_at IS NULL OR last_seen_at IS NULL"
            )
        )
        with op.batch_alter_table("campaign_daily_stats") as batch:
            batch.alter_column("first_seen_at", existing_type=sa.DateTime(), nullable=False)
            batch.alter_column("last_seen_at", existing_type=sa.DateTime(), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("campaign_daily_stats") as batch:
        batch.drop_index("ix_campaign_daily_stats_payload_hash")
        batch.drop_constraint("fk_campaign_daily_stats_sync_job", type_="foreignkey")
        for name in (
            "data_revision",
            "sync_job_id",
            "payload_hash",
            "last_seen_at",
            "first_seen_at",
            "source_updated_at",
        ):
            batch.drop_column(name)
    with op.batch_alter_table("sync_jobs") as batch:
        batch.drop_column("details")
    with op.batch_alter_table("seller_accounts") as batch:
        for name in (
            "validation_failure_reason",
            "last_validated_at",
            "account_access",
            "analytics_access",
            "promotion_access",
            "last_successful_cursor",
            "token_masked",
        ):
            batch.drop_column(name)
