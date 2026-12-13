"""Purchase requests: WITHDRAWN status

Revision ID: 0143_pr_withdrawn
Revises: 0142_inventory_useful_life
Create Date: 2026-12-13

Issue #508: a requester (or the board) can withdraw an open request.
Historized like a rejection (ADR 0005): status + who/when, no delete.
The enum value is the member NAME (uppercase), see CLAUDE.md; ADD VALUE
can't run inside a transaction, hence autocommit_block() (as in 0053).
"""
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0143_pr_withdrawn"
down_revision: Union[str, None] = "0142_inventory_useful_life"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE purchaserequeststatus ADD VALUE IF NOT EXISTS 'WITHDRAWN'")
    op.add_column("purchase_requests", sa.Column(
        "withdrawn_by_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    ))
    op.add_column("purchase_requests", sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    # The enum value stays: Postgres has no ALTER TYPE ... DROP VALUE (see 0053).
    op.drop_column("purchase_requests", "withdrawn_at")
    op.drop_column("purchase_requests", "withdrawn_by_id")
