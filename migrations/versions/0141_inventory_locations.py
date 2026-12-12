"""Inventory: managed storage locations

Revision ID: 0141_inventory_locations
Revises: 0140_inspections
Create Date: 2026-12-12

Issue #502: the free-text inventory_items.storage_location becomes a
club-managed list (inventory_locations), like the categories. Every
distinct trimmed text becomes one location; the column goes away.
"""
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0141_inventory_locations"
down_revision: Union[str, None] = "0140_inspections"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inventory_locations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False, unique=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.add_column("inventory_items", sa.Column(
        "location_id", sa.String(36),
        sa.ForeignKey("inventory_locations.id", ondelete="SET NULL"), nullable=True,
    ))
    op.create_index("ix_inventory_items_location_id", "inventory_items", ["location_id"])

    op.execute("""
        INSERT INTO inventory_locations (id, name)
        SELECT gen_random_uuid()::text, name FROM (
            SELECT DISTINCT btrim(storage_location) AS name FROM inventory_items
            WHERE btrim(coalesce(storage_location, '')) <> ''
        ) AS names
    """)
    op.execute("""
        UPDATE inventory_items i SET location_id = l.id
        FROM inventory_locations l WHERE l.name = btrim(i.storage_location)
    """)
    op.drop_column("inventory_items", "storage_location")


def downgrade() -> None:
    op.add_column("inventory_items", sa.Column("storage_location", sa.String(255), nullable=True))
    op.execute("""
        UPDATE inventory_items i SET storage_location = l.name
        FROM inventory_locations l WHERE l.id = i.location_id
    """)
    op.drop_index("ix_inventory_items_location_id", table_name="inventory_items")
    op.drop_column("inventory_items", "location_id")
    op.drop_table("inventory_locations")
