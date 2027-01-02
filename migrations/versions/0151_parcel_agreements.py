"""Special agreements with a parcel's leaseholders

Revision ID: 0151_parcel_agreements
Revises: 0150_insurance_pricing_mode
Create Date: 2027-01-02

Issue #568, ADR 0164.
"""
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0151_parcel_agreements"
down_revision: Union[str, None] = "0150_insurance_pricing_mode"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "parcel_agreements",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("parcel_id", sa.String(36), sa.ForeignKey("parcels.id", ondelete="CASCADE"), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("ended_on", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_parcel_agreements_parcel_id", "parcel_agreements", ["parcel_id"])


def downgrade() -> None:
    op.drop_table("parcel_agreements")
