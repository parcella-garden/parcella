"""Payments for a deposit: received, paid back, kept back

Revision ID: 0153_deposit_payments
Revises: 0152_parcel_deposits
Create Date: 2027-01-02

Issue #571, ADR 0166.
"""
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0153_deposit_payments"
down_revision: Union[str, None] = "0152_parcel_deposits"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "deposit_payments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("deposit_id", sa.String(36), sa.ForeignKey("parcel_deposits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.Enum("RECEIVED", "PAID_BACK", "KEPT", name="depositpaymentkind"), nullable=False),
        sa.Column("amount", sa.Numeric(10, 2), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=False),
        sa.Column("note", sa.String(255), nullable=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("finance_accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("recorded_by_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_deposit_payments_deposit_id", "deposit_payments", ["deposit_id"])
    op.create_index("ix_deposit_payments_account_id", "deposit_payments", ["account_id"])


def downgrade() -> None:
    op.drop_table("deposit_payments")
    op.execute("DROP TYPE depositpaymentkind")
