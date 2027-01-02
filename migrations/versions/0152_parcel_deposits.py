"""The deposit agreed with a parcel's leaseholders

Revision ID: 0152_parcel_deposits
Revises: 0151_parcel_agreements
Create Date: 2027-01-02

Issue #570, ADR 0165.
"""
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0152_parcel_deposits"
down_revision: Union[str, None] = "0151_parcel_agreements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "parcel_deposits",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("parcel_id", sa.String(36), sa.ForeignKey("parcels.id", ondelete="CASCADE"), nullable=False),
        sa.Column("amount", sa.Numeric(10, 2), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("ended_on", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_parcel_deposits_parcel_id", "parcel_deposits", ["parcel_id"])


def downgrade() -> None:
    op.drop_table("parcel_deposits")
