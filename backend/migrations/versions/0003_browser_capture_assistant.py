"""Manual Chrome browser capture assistant.

Revision ID: 0003
Revises: 0002
Create Date: 2026-07-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _add_missing_columns(table: str, additions: dict[str, sa.Column[object]]) -> None:
    inspector = sa.inspect(op.get_bind())
    existing = {item["name"] for item in inspector.get_columns(table)}
    missing = [column for name, column in additions.items() if name not in existing]
    if missing:
        with op.batch_alter_table(table) as batch:
            for column in missing:
                batch.add_column(column)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "browser_devices" not in tables:
        op.create_table(
            "browser_devices",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(length=160), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
            sa.Column("token_masked", sa.String(length=80), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index(
            "ix_browser_device_active",
            "browser_devices",
            ["revoked_at", "expires_at"],
        )

    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "browser_pairing_codes" not in tables:
        op.create_table(
            "browser_pairing_codes",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("code_hash", sa.String(length=64), nullable=False, unique=True),
            sa.Column("created_by", sa.String(length=160), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "device_id",
                sa.Integer(),
                sa.ForeignKey("browser_devices.id", ondelete="SET NULL"),
                nullable=True,
            ),
        )
        op.create_index(
            "ix_browser_pairing_codes_expires_at",
            "browser_pairing_codes",
            ["expires_at"],
        )
        op.create_index(
            "ix_browser_pairing_expiry",
            "browser_pairing_codes",
            ["expires_at", "used_at"],
        )

    _add_missing_columns(
        "product_snapshots",
        {
            "data_source": sa.Column(
                "data_source",
                sa.String(length=80),
                nullable=False,
                server_default="legacy",
            ),
            "client_observed_at": sa.Column(
                "client_observed_at", sa.DateTime(timezone=True), nullable=True
            ),
            "collector_version": sa.Column(
                "collector_version", sa.String(length=120), nullable=True
            ),
            "selector_version": sa.Column("selector_version", sa.String(length=120), nullable=True),
            "source_url": sa.Column("source_url", sa.String(length=1000), nullable=True),
            "title": sa.Column("title", sa.String(length=500), nullable=True),
            "brand": sa.Column("brand", sa.String(length=240), nullable=True),
            "seller_name": sa.Column("seller_name", sa.String(length=240), nullable=True),
            "main_image_url": sa.Column("main_image_url", sa.String(length=1000), nullable=True),
            "region": sa.Column("region", sa.String(length=160), nullable=True),
            "notes": sa.Column("notes", sa.Text(), nullable=True),
            "field_confidence": sa.Column("field_confidence", sa.JSON(), nullable=True),
            "parse_warnings": sa.Column("parse_warnings", sa.JSON(), nullable=True),
            "payload_hash": sa.Column("payload_hash", sa.String(length=64), nullable=True),
            "first_seen_at": sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=True),
            "last_seen_at": sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
            "deleted_at": sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
            "deleted_by": sa.Column("deleted_by", sa.String(length=160), nullable=True),
            "deletion_reason": sa.Column("deletion_reason", sa.String(length=500), nullable=True),
        },
    )

    _add_missing_columns(
        "search_position_observations",
        {
            "collector_version": sa.Column(
                "collector_version", sa.String(length=120), nullable=True
            ),
            "client_observed_at": sa.Column(
                "client_observed_at", sa.DateTime(timezone=True), nullable=True
            ),
            "data_source": sa.Column(
                "data_source",
                sa.String(length=80),
                nullable=False,
                server_default="legacy",
            ),
            "source_url": sa.Column("source_url", sa.String(length=1000), nullable=True),
            "confidence": sa.Column("confidence", sa.String(length=20), nullable=True),
            "parse_warnings": sa.Column("parse_warnings", sa.JSON(), nullable=True),
            "payload_hash": sa.Column("payload_hash", sa.String(length=64), nullable=True),
        },
    )
    inspector = sa.inspect(bind)
    indexes = {item["name"] for item in inspector.get_indexes("search_position_observations")}
    if "ix_search_position_observations_payload_hash" not in indexes:
        op.create_index(
            "ix_search_position_observations_payload_hash",
            "search_position_observations",
            ["payload_hash"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    search_columns = {
        item["name"] for item in inspector.get_columns("search_position_observations")
    }
    search_indexes = {
        item["name"] for item in inspector.get_indexes("search_position_observations")
    }
    if "ix_search_position_observations_payload_hash" in search_indexes:
        op.drop_index(
            "ix_search_position_observations_payload_hash",
            table_name="search_position_observations",
        )
    with op.batch_alter_table("search_position_observations") as batch:
        for name in (
            "payload_hash",
            "parse_warnings",
            "confidence",
            "source_url",
            "data_source",
            "collector_version",
        ):
            if name in search_columns:
                batch.drop_column(name)

    snapshot_columns = {item["name"] for item in inspector.get_columns("product_snapshots")}
    with op.batch_alter_table("product_snapshots") as batch:
        for name in (
            "deletion_reason",
            "deleted_by",
            "deleted_at",
            "last_seen_at",
            "first_seen_at",
            "payload_hash",
            "parse_warnings",
            "field_confidence",
            "notes",
            "region",
            "main_image_url",
            "seller_name",
            "brand",
            "title",
            "source_url",
            "selector_version",
            "collector_version",
            "data_source",
            "client_observed_at",
        ):
            if name in snapshot_columns:
                batch.drop_column(name)

    tables = set(inspector.get_table_names())
    if "browser_pairing_codes" in tables:
        op.drop_table("browser_pairing_codes")
    if "browser_devices" in tables:
        op.drop_table("browser_devices")
