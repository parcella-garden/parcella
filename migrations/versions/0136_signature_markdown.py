"""Signature documents written as Markdown

Revision ID: 0136_signature_markdown
Revises: 0135_process_signatures
Create Date: 2026-11-29

Issue #282 part 3 (ADR 0150): a signature document can be a note rendered by
Parcella (source MARKDOWN), personal or a lease; the layout of the uploaded
master; the per-sending copy and the board's address on a request.
"""
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0136_signature_markdown"
down_revision: Union[str, None] = "0135_process_signatures"
branch_labels = None
depends_on = None

SOURCE = sa.Enum("TEMPLATE", "MARKDOWN", name="signaturesource")
KIND = sa.Enum("PERSONAL", "LEASE", name="signaturekind")


def upgrade() -> None:
    bind = op.get_bind()
    SOURCE.create(bind, checkfirst=True)
    KIND.create(bind, checkfirst=True)
    op.alter_column("signature_documents", "template_id", existing_type=sa.String(100), nullable=True)
    op.add_column("signature_documents", sa.Column("source", SOURCE, server_default="TEMPLATE", nullable=False))
    op.add_column("signature_documents", sa.Column("kind", KIND, server_default="PERSONAL", nullable=False))
    op.add_column("signature_documents", sa.Column(
        "note_id", sa.String(36), sa.ForeignKey("notes.id", ondelete="SET NULL"), nullable=True))
    op.add_column("signature_documents", sa.Column("max_signers", sa.Integer(), server_default="6", nullable=False))
    op.add_column("signature_documents", sa.Column("board_signs", sa.Boolean(), server_default="false", nullable=False))
    op.add_column("signature_documents", sa.Column("layout", sa.JSON(), nullable=True))
    op.add_column("signature_documents", sa.Column("uploaded_fingerprint", sa.String(64), nullable=True))
    op.add_column("signature_requests", sa.Column("provider_template_id", sa.String(100), nullable=True))
    op.add_column("signature_requests", sa.Column("board_email", sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column("signature_requests", "board_email")
    op.drop_column("signature_requests", "provider_template_id")
    for column in ("uploaded_fingerprint", "layout", "board_signs", "max_signers", "note_id", "kind", "source"):
        op.drop_column("signature_documents", column)
    op.alter_column("signature_documents", "template_id", existing_type=sa.String(100), nullable=False)
    bind = op.get_bind()
    KIND.drop(bind, checkfirst=True)
    SOURCE.drop(bind, checkfirst=True)
