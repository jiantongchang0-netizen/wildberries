"""Competitor monitoring configuration and collection jobs.

Revision ID: 0003
Revises: 0002
Create Date: 2026-07-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "competitor_monitoring_configs" not in tables:
        op.create_table(
            "competitor_monitoring_configs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "product_id",
                sa.Integer(),
                sa.ForeignKey("products.id", ondelete="CASCADE"),
                nullable=False,
                unique=True,
            ),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("region", sa.String(length=160), nullable=False, server_default="Москва"),
            sa.Column("keywords", sa.JSON(), nullable=False),
            sa.Column(
                "collection_frequency",
                sa.String(length=30),
                nullable=False,
                server_default="manual",
            ),
            sa.Column("max_search_pages", sa.Integer(), nullable=False, server_default="1"),
            sa.Column(
                "collect_product_page", sa.Boolean(), nullable=False, server_default=sa.true()
            ),
            sa.Column(
                "collect_search_position", sa.Boolean(), nullable=False, server_default=sa.true()
            ),
            sa.Column("save_evidence", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("last_collected_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("next_collection_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("consecutive_failures", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("auto_paused", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
        )
        op.create_index(
            "ix_competitor_monitoring_configs_product_id",
            "competitor_monitoring_configs",
            ["product_id"],
        )
        op.create_index(
            "ix_competitor_monitoring_configs_next_collection_at",
            "competitor_monitoring_configs",
            ["next_collection_at"],
        )
        op.create_index(
            "ix_competitor_monitoring_due",
            "competitor_monitoring_configs",
            ["enabled", "next_collection_at"],
        )

    if "collection_jobs" not in tables:
        op.create_table(
            "collection_jobs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "product_id",
                sa.Integer(),
                sa.ForeignKey("products.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("job_type", sa.String(length=40), nullable=False, server_default="manual"),
            sa.Column("status", sa.String(length=40), nullable=False, server_default="queued"),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error_code", sa.String(length=80), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("collector_version", sa.String(length=120), nullable=True),
            sa.Column("selector_version", sa.String(length=120), nullable=True),
            sa.Column("records_created", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("records_updated", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("evidence_path", sa.String(length=1000), nullable=True),
            sa.Column("duration_ms", sa.Integer(), nullable=True),
        )
        op.create_index(
            "ix_collection_job_product_created", "collection_jobs", ["product_id", "created_at"]
        )
        op.create_index(
            "ix_collection_job_status_created", "collection_jobs", ["status", "created_at"]
        )

    inspector = sa.inspect(bind)
    snapshot_columns = {item["name"] for item in inspector.get_columns("product_snapshots")}
    snapshot_additions = {
        "payload_hash": sa.Column("payload_hash", sa.String(length=64), nullable=True),
        "first_seen_at": sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=True),
        "last_seen_at": sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
    }
    missing_snapshots = [name for name in snapshot_additions if name not in snapshot_columns]
    if missing_snapshots:
        with op.batch_alter_table("product_snapshots") as batch:
            for name in missing_snapshots:
                batch.add_column(snapshot_additions[name])
        op.execute(
            sa.text(
                "UPDATE product_snapshots SET "
                "first_seen_at = COALESCE(first_seen_at, observed_at), "
                "last_seen_at = COALESCE(last_seen_at, observed_at)"
            )
        )
        with op.batch_alter_table("product_snapshots") as batch:
            batch.alter_column("first_seen_at", existing_type=sa.DateTime(), nullable=False)
            batch.alter_column("last_seen_at", existing_type=sa.DateTime(), nullable=False)
    inspector = sa.inspect(bind)
    snapshot_indexes = {item["name"] for item in inspector.get_indexes("product_snapshots")}
    if "ix_product_snapshots_payload_hash" not in snapshot_indexes:
        op.create_index("ix_product_snapshots_payload_hash", "product_snapshots", ["payload_hash"])

    position_columns = {
        item["name"] for item in inspector.get_columns("search_position_observations")
    }
    if "selector_version" not in position_columns:
        with op.batch_alter_table("search_position_observations") as batch:
            batch.add_column(sa.Column("selector_version", sa.String(length=120), nullable=True))


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    position_columns = {
        item["name"] for item in inspector.get_columns("search_position_observations")
    }
    if "selector_version" in position_columns:
        with op.batch_alter_table("search_position_observations") as batch:
            batch.drop_column("selector_version")

    snapshot_columns = {item["name"] for item in inspector.get_columns("product_snapshots")}
    if "payload_hash" in snapshot_columns:
        indexes = {item["name"] for item in inspector.get_indexes("product_snapshots")}
        if "ix_product_snapshots_payload_hash" in indexes:
            op.drop_index("ix_product_snapshots_payload_hash", table_name="product_snapshots")
    with op.batch_alter_table("product_snapshots") as batch:
        for name in ("last_seen_at", "first_seen_at", "payload_hash"):
            if name in snapshot_columns:
                batch.drop_column(name)

    tables = set(inspector.get_table_names())
    if "collection_jobs" in tables:
        op.drop_table("collection_jobs")
    if "competitor_monitoring_configs" in tables:
        op.drop_table("competitor_monitoring_configs")
