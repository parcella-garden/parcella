"""Inventory: useful life for straight-line depreciation

Revision ID: 0142_inventory_useful_life
Revises: 0141_inventory_locations
Create Date: 2026-12-12

Issue #504 (ADR 0158): a useful life in years per item. The book value is
calculated from it; nothing is stored besides the number of years.
"""
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0142_inventory_useful_life"
down_revision: Union[str, None] = "0141_inventory_locations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("inventory_items", sa.Column("useful_life_years", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("inventory_items", "useful_life_years")
