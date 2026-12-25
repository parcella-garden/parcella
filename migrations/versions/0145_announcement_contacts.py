"""Announcements: messages to picked external contacts

Revision ID: 0145_announcement_contacts
Revises: 0144_contact_website
Create Date: 2026-12-25

Issue #521: a message to external contacts stores their ids, like the
ones to applicants and parcels.
"""
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0145_announcement_contacts"
down_revision: Union[str, None] = "0144_contact_website"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("announcements", sa.Column("audience_contact_ids", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("announcements", "audience_contact_ids")
