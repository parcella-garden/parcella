"""Helpdesk conversations: when they came in

Revision ID: 0139_helpdesk_created_at
Revises: 0138_signature_template_files
Create Date: 2026-12-06

Issue #467: reporting counts new tickets per quarter by the helpdesk's own
creation date. Nullable: existing rows are filled by one full re-sync
(app/helpdesk/sync.py), not here -- only the helpdesk knows the date.
"""
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0139_helpdesk_created_at"
down_revision: Union[str, None] = "0138_signature_template_files"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("helpdesk_conversation_links",
                  sa.Column("external_created_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("helpdesk_conversation_links", "external_created_at")
