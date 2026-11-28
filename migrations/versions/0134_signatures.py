"""Documents sent for an electronic signature

Revision ID: 0134_signatures
Revises: 0133_custom_fields
Create Date: 2026-11-28

Issue #282 (ADR 0149): signature documents (a template in the signing
service plus a field map) and one request per document sent to a member
or applicant.
"""
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0134_signatures"
down_revision: Union[str, None] = "0133_custom_fields"
branch_labels = None
depends_on = None

AUDIENCE = sa.Enum("MEMBER", "APPLICANT", "BOTH", name="signatureaudience")
STATUS = sa.Enum("SENT", "COMPLETED", "DECLINED", "EXPIRED", name="signaturerequeststatus")


def upgrade() -> None:
    op.create_table(
        "signature_documents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("template_id", sa.String(100), nullable=False),
        sa.Column("audience", AUDIENCE, nullable=False),
        sa.Column("field_map", sa.JSON(), nullable=False),
        sa.Column("sets_email_consent", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "signature_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("document_id", sa.String(36), sa.ForeignKey("signature_documents.id"), nullable=False),
        sa.Column("member_id", sa.String(36), sa.ForeignKey("members.id", ondelete="CASCADE"), nullable=True),
        sa.Column("applicant_id", sa.String(36), sa.ForeignKey("applicants.id", ondelete="CASCADE"), nullable=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("status", STATUS, nullable=False),
        sa.Column("provider_submission_id", sa.String(100), nullable=True),
        sa.Column("sent_by_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("returned_values", sa.JSON(), nullable=True),
        sa.Column("settled_sources", sa.JSON(), nullable=True),
        sa.Column("files", sa.JSON(), nullable=True),
        sa.Column("filing_error", sa.String(300), nullable=True),
        sa.CheckConstraint("(member_id IS NULL) <> (applicant_id IS NULL)", name="ck_signature_requests_one_subject"),
    )
    for column in ("document_id", "member_id", "applicant_id", "provider_submission_id"):
        op.create_index(f"ix_signature_requests_{column}", "signature_requests", [column])


def downgrade() -> None:
    op.drop_table("signature_requests")
    op.drop_table("signature_documents")
    STATUS.drop(op.get_bind(), checkfirst=True)
    AUDIENCE.drop(op.get_bind(), checkfirst=True)
