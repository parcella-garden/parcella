"""Configurable insurances, packages with yearly prices, and contracts

Revision ID: 0149_configurable_insurance
Revises: 0148_contact_persons
Create Date: 2026-12-28

Issue #542, ADR 0162. DELETES all insurance data entered so far, on
purpose: it can't be mapped to contracts reliably and is entered again by
hand. Finalized invoices keep their lines.
"""
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0149_configurable_insurance"
down_revision: Union[str, None] = "0148_contact_persons"
branch_labels = None
depends_on = None


def _id():
    return sa.Column("id", sa.String(36), primary_key=True)


def _ref(name, target, nullable=False, **kwargs):
    return sa.Column(name, sa.String(36), sa.ForeignKey(f"{target}.id", **kwargs), nullable=nullable)


def _stamp(name):
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def _index(table, *columns):
    for column in columns:
        op.create_index(f"ix_{table}_{column}", table, [column])


def upgrade() -> None:
    op.drop_table("accident_insurance_additional_persons")
    op.drop_table("accident_insurance_household_members")
    op.drop_table("parcel_insurance")
    op.drop_table("property_insurance_packages")
    op.drop_table("insurance_configuration")
    op.execute("DELETE FROM sample_data_records WHERE module = 'insurance'")

    op.create_table(
        "insurances",
        _id(),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("sort_order", sa.Integer, nullable=False),
        _stamp("created_at"),
    )
    op.create_table(
        "insurance_packages",
        _id(),
        _ref("insurance_id", "insurances", ondelete="CASCADE"),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("sort_order", sa.Integer, nullable=False),
        _stamp("created_at"),
    )
    _index("insurance_packages", "insurance_id")
    op.create_table(
        "insurance_package_prices",
        _id(),
        _ref("package_id", "insurance_packages", ondelete="CASCADE"),
        sa.Column("year", sa.Integer, nullable=False),
        sa.Column("amount_eur", sa.Numeric(8, 2), nullable=False),
        sa.Column("additional_person_amount_eur", sa.Numeric(8, 2), nullable=True),
        sa.UniqueConstraint("package_id", "year", name="uq_insurance_package_price_year"),
    )
    _index("insurance_package_prices", "package_id")
    op.create_table(
        "insurance_contracts",
        _id(),
        _ref("parcel_id", "parcels", ondelete="CASCADE"),
        _ref("package_id", "insurance_packages"),
        _ref("insurance_id", "insurances"),
        sa.Column("valid_from", sa.Date, nullable=False),
        sa.Column("valid_until", sa.Date, nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        _stamp("created_at"),
        sa.UniqueConstraint("parcel_id", "insurance_id", "valid_from", name="uq_insurance_contract_start"),
    )
    _index("insurance_contracts", "parcel_id", "package_id", "insurance_id")
    op.create_table(
        "insurance_contract_persons",
        _id(),
        _ref("contract_id", "insurance_contracts", ondelete="CASCADE"),
        _ref("member_id", "members", ondelete="CASCADE"),
        sa.Column("is_additional", sa.Boolean, nullable=False),
        sa.UniqueConstraint("contract_id", "member_id", name="uq_insurance_contract_person"),
    )
    _index("insurance_contract_persons", "contract_id", "member_id")

    op.add_column("invoice_line_items", _ref("insurance_id", "insurances", nullable=True, ondelete="SET NULL"))
    op.add_column("invoice_line_items", sa.Column("insurance_year", sa.Integer, nullable=True))
    _index("invoice_line_items", "insurance_id")


def downgrade() -> None:
    """Back to the old tables, but empty: neither direction keeps the data."""
    op.drop_column("invoice_line_items", "insurance_year")
    op.drop_column("invoice_line_items", "insurance_id")
    op.drop_table("insurance_contract_persons")
    op.drop_table("insurance_contracts")
    op.drop_table("insurance_package_prices")
    op.drop_table("insurance_packages")
    op.drop_table("insurances")
    op.execute("DELETE FROM sample_data_records WHERE module = 'insurance'")

    op.create_table(
        "insurance_configuration",
        _id(),
        sa.Column("year", sa.Integer, nullable=False),
        sa.Column("accident_base_amount_eur", sa.Numeric(8, 2), nullable=False),
        sa.Column("accident_additional_amount_eur", sa.Numeric(8, 2), nullable=False),
        _stamp("created_at"),
        _stamp("updated_at"),
    )
    op.create_index("ix_insurance_configuration_year", "insurance_configuration", ["year"], unique=True)
    op.create_table(
        "property_insurance_packages",
        _id(),
        sa.Column("year", sa.Integer, nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("amount_eur", sa.Numeric(8, 2), nullable=False),
        sa.Column("sort_order", sa.Integer, nullable=False),
        _stamp("created_at"),
    )
    _index("property_insurance_packages", "year")
    op.create_table(
        "parcel_insurance",
        _id(),
        _ref("parcel_id", "parcels", ondelete="CASCADE"),
        sa.Column("year", sa.Integer, nullable=False),
        sa.Column("has_property_insurance", sa.Boolean, nullable=False),
        _ref("property_package_id", "property_insurance_packages", nullable=True, ondelete="SET NULL"),
        sa.Column("has_accident_insurance", sa.Boolean, nullable=False),
        _stamp("created_at"),
        _stamp("updated_at"),
        sa.UniqueConstraint("parcel_id", "year", name="uq_parcel_insurance_year"),
    )
    _index("parcel_insurance", "parcel_id")
    for table, constraint in (
        ("accident_insurance_household_members", "uq_accident_household_member"),
        ("accident_insurance_additional_persons", "uq_insurance_member"),
    ):
        op.create_table(
            table,
            _id(),
            _ref("parcel_insurance_id", "parcel_insurance", ondelete="CASCADE"),
            _ref("member_id", "members", ondelete="CASCADE"),
            _stamp("created_at"),
            sa.UniqueConstraint("parcel_insurance_id", "member_id", name=constraint),
        )
        _index(table, "parcel_insurance_id", "member_id")
