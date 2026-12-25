"""Custom fields for external contacts

Revision ID: 0146_contact_custom_fields
Revises: 0145_announcement_contacts
Create Date: 2026-12-25

Issue #522: a fourth custom-field target (ADR 0147, 0154).
"""
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0146_contact_custom_fields"
down_revision: Union[str, None] = "0145_announcement_contacts"
branch_labels = None
depends_on = None

TABLE = "custom_field_values"
ONE_OWNER = "ck_custom_field_values_one_owner"


def upgrade() -> None:
    # Enum name, not value (CLAUDE.md); ADD VALUE can't run in a transaction.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE customfieldtarget ADD VALUE IF NOT EXISTS 'EXTERNAL_CONTACT'")
    op.add_column(TABLE, sa.Column(
        "external_contact_id", sa.String(36), sa.ForeignKey("external_contacts.id", ondelete="CASCADE"), nullable=True,
    ))
    op.create_index("ix_custom_field_values_external_contact_id", TABLE, ["external_contact_id"])
    op.create_unique_constraint("uq_custom_field_values_external_contact", TABLE, ["field_id", "external_contact_id"])
    op.drop_constraint(ONE_OWNER, TABLE, type_="check")
    op.create_check_constraint(
        ONE_OWNER, TABLE, "num_nonnulls(member_id, parcel_id, inspection_id, external_contact_id) = 1",
    )


def downgrade() -> None:
    op.execute("DELETE FROM custom_field_values WHERE external_contact_id IS NOT NULL")
    op.execute("DELETE FROM custom_fields WHERE target = 'EXTERNAL_CONTACT'")
    op.drop_constraint(ONE_OWNER, TABLE, type_="check")
    op.create_check_constraint(ONE_OWNER, TABLE, "num_nonnulls(member_id, parcel_id, inspection_id) = 1")
    op.drop_constraint("uq_custom_field_values_external_contact", TABLE, type_="unique")
    op.drop_index("ix_custom_field_values_external_contact_id", TABLE)
    op.drop_column(TABLE, "external_contact_id")
    # The enum value EXTERNAL_CONTACT stays: Postgres has no DROP VALUE (see 0030).
