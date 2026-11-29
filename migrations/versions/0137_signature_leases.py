"""Leases: one signature request for a plot, signed by all leaseholders and the board

Revision ID: 0137_signature_leases
Revises: 0136_signature_markdown
Create Date: 2026-11-29

Issue #282 part 3 (ADR 0150): a request can be for a plot (parcel_id) with
one row per signer.
"""
from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0137_signature_leases"
down_revision: Union[str, None] = "0136_signature_markdown"
branch_labels = None
depends_on = None

ROLE = sa.Enum("LEASEHOLDER", "BOARD", name="signerrole")
# Exists since 0134: reuse it, don't create it again.
STATUS = postgresql.ENUM("SENT", "COMPLETED", "DECLINED", "EXPIRED", name="signaturerequeststatus", create_type=False)


def upgrade() -> None:
    op.add_column("signature_requests", sa.Column(
        "parcel_id", sa.String(36), sa.ForeignKey("parcels.id", ondelete="CASCADE"), nullable=True))
    op.create_index("ix_signature_requests_parcel_id", "signature_requests", ["parcel_id"])
    op.drop_constraint("ck_signature_requests_one_subject", "signature_requests", type_="check")
    op.create_check_constraint("ck_signature_requests_one_subject", "signature_requests",
                               "num_nonnulls(member_id, applicant_id, parcel_id) = 1")
    op.create_table(
        "signature_signers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("request_id", sa.String(36), sa.ForeignKey("signature_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("role", ROLE, nullable=False),
        sa.Column("member_id", sa.String(36), sa.ForeignKey("members.id", ondelete="SET NULL"), nullable=True),
        sa.Column("applicant_id", sa.String(36), sa.ForeignKey("applicants.id", ondelete="CASCADE"), nullable=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("name", sa.String(200), nullable=True),
        sa.Column("status", STATUS, nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("returned_values", sa.JSON(), nullable=True),
        sa.Column("settled_sources", sa.JSON(), nullable=True),
    )
    for column in ("request_id", "member_id", "applicant_id"):
        op.create_index(f"ix_signature_signers_{column}", "signature_signers", [column])


def downgrade() -> None:
    op.drop_table("signature_signers")
    ROLE.drop(op.get_bind(), checkfirst=True)
    op.drop_constraint("ck_signature_requests_one_subject", "signature_requests", type_="check")
    op.create_check_constraint("ck_signature_requests_one_subject", "signature_requests",
                               "(member_id IS NULL) <> (applicant_id IS NULL)")
    op.drop_index("ix_signature_requests_parcel_id", "signature_requests")
    op.drop_column("signature_requests", "parcel_id")
