"""Process checkboxes ticked by a signature

Revision ID: 0135_process_signatures
Revises: 0134_signatures
Create Date: 2026-11-28

Issue #282 part 2 (ADR 0149): a checkbox field of a process template can
name a signature document; signing it ticks the box in the running process.
"""
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0135_process_signatures"
down_revision: Union[str, None] = "0134_signatures"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("process_template_fields", "process_fields"):
        op.add_column(table, sa.Column(
            "signature_document_id", sa.String(36),
            sa.ForeignKey("signature_documents.id", ondelete="SET NULL"), nullable=True,
        ))
    op.add_column("signature_requests", sa.Column(
        "process_field_id", sa.String(36), sa.ForeignKey("process_fields.id", ondelete="SET NULL"), nullable=True,
    ))
    op.create_index("ix_signature_requests_process_field_id", "signature_requests", ["process_field_id"])


def downgrade() -> None:
    op.drop_index("ix_signature_requests_process_field_id", "signature_requests")
    op.drop_column("signature_requests", "process_field_id")
    for table in ("process_fields", "process_template_fields"):
        op.drop_column(table, "signature_document_id")
