"""External contacts: website

Revision ID: 0144_contact_website
Revises: 0143_pr_withdrawn
Create Date: 2026-12-25

Issue #519. Companies only; nullable, so existing contacts need no backfill.
"""
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0144_contact_website"
down_revision: Union[str, None] = "0143_pr_withdrawn"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("external_contacts", sa.Column("website", sa.String(2048), nullable=True))


def downgrade() -> None:
    op.drop_column("external_contacts", "website")
