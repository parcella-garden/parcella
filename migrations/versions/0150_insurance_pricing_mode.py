"""How an insurance package is charged: per parcel, person, household, or as a levy

Revision ID: 0150_insurance_pricing_mode
Revises: 0149_configurable_insurance
Create Date: 2026-12-28

Issue #542, ADR 0162. Until now an empty additional_person_amount_eur
meant "per parcel" and a set one "per household".
"""
from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0150_insurance_pricing_mode"
down_revision: Union[str, None] = "0149_configurable_insurance"
branch_labels = None
depends_on = None

MODE = postgresql.ENUM(
    "FIXED_PER_PARCEL", "FIXED_PER_PERSON", "PER_HOUSEHOLD", "GENERAL_LEVY",
    name="insurancepricingmode", create_type=False,
)


def upgrade() -> None:
    MODE.create(op.get_bind())
    op.add_column("insurance_package_prices", sa.Column(
        "pricing_mode", MODE, nullable=False, server_default="FIXED_PER_PARCEL",
    ))
    op.execute(
        "UPDATE insurance_package_prices SET pricing_mode = 'PER_HOUSEHOLD' "
        "WHERE additional_person_amount_eur IS NOT NULL"
    )
    op.alter_column("insurance_package_prices", "pricing_mode", server_default=None)
    op.add_column("invoice_line_items", sa.Column("insurance_levy_package_id", sa.String(36), sa.ForeignKey(
        "insurance_packages.id", ondelete="SET NULL", name="fk_invoice_line_items_insurance_levy_package_id",
    ), nullable=True))
    op.create_index(
        "ix_invoice_line_items_insurance_levy_package_id", "invoice_line_items", ["insurance_levy_package_id"],
    )


def downgrade() -> None:
    op.drop_column("invoice_line_items", "insurance_levy_package_id")
    op.drop_column("insurance_package_prices", "pricing_mode")
    MODE.drop(op.get_bind())
