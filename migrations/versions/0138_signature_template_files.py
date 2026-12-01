"""Markdown signature forms come from .md files, not notes

Revision ID: 0138_signature_template_files
Revises: 0137_signature_leases
Create Date: 2026-12-01

ADR 0150 (amended): a Markdown form is a file in a freely chosen templates
folder of the cloud storage (or Parcella's own private folder without one),
no longer a note. Unreleased feature: existing documents just pick their
file again.
"""
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0138_signature_template_files"
down_revision: Union[str, None] = "0137_signature_leases"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("signature_documents", sa.Column("template_file", sa.String(255), nullable=True))
    op.drop_column("signature_documents", "note_id")


def downgrade() -> None:
    op.add_column("signature_documents", sa.Column(
        "note_id", sa.String(36), sa.ForeignKey("notes.id", ondelete="SET NULL"), nullable=True))
    op.drop_column("signature_documents", "template_file")
