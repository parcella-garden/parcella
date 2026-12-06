"""Parcel inspections with a configurable checklist

Revision ID: 0140_inspections
Revises: 0139_helpdesk_created_at
Create Date: 2026-12-06

Issue #469 (ADR 0154): inspection rounds and inspections. The checklist is
custom fields with the new target INSPECTION and the new kind RATING (a
traffic light); their values hang off the inspection. Four rating fields
are seeded as a starting point, editable in Admin -> Custom fields.
"""
import uuid
from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0140_inspections"
down_revision: Union[str, None] = "0139_helpdesk_created_at"
branch_labels = None
depends_on = None

RATING = postgresql.ENUM("RED", "YELLOW", "GREEN", name="inspectionrating", create_type=False)

CHECKLIST = [
    ("cultivated-area", "Cultivated area"),
    ("plants-that-dont-belong", "Plants that don't belong (neophytes, conifers)"),
    ("buildings", "Buildings (only one allowed)"),
    ("hedges-and-fences", "Hedges and fences"),
]


def upgrade() -> None:
    # Enum names, not values (CLAUDE.md); ADD VALUE can't run in a transaction.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE customfieldtarget ADD VALUE IF NOT EXISTS 'INSPECTION'")
        op.execute("ALTER TYPE customfieldkind ADD VALUE IF NOT EXISTS 'RATING'")

    postgresql.ENUM("RED", "YELLOW", "GREEN", name="inspectionrating").create(op.get_bind(), checkfirst=True)
    op.create_table(
        "inspection_rounds",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("planned_on", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "inspections",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("round_id", sa.String(36), sa.ForeignKey("inspection_rounds.id", ondelete="SET NULL"), nullable=True),
        sa.Column("parcel_id", sa.String(36), sa.ForeignKey("parcels.id", ondelete="CASCADE"), nullable=False),
        sa.Column("inspected_on", sa.Date(), nullable=False),
        sa.Column("inspectors", sa.String(300), nullable=True),
        sa.Column("member_present", sa.Boolean(), nullable=True),
        sa.Column("seen_inside", sa.Boolean(), nullable=True),
        sa.Column("overall", RATING, nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("round_id", "parcel_id", name="uq_inspections_round_parcel"),
    )
    op.create_index("ix_inspections_round_id", "inspections", ["round_id"])
    op.create_index("ix_inspections_parcel_id", "inspections", ["parcel_id"])
    op.create_index("ix_inspections_inspected_on", "inspections", ["inspected_on"])
    op.create_index("ix_inspections_overall", "inspections", ["overall"])

    op.add_column("custom_field_values", sa.Column(
        "inspection_id", sa.String(36), sa.ForeignKey("inspections.id", ondelete="CASCADE"), nullable=True,
    ))
    op.create_index("ix_custom_field_values_inspection_id", "custom_field_values", ["inspection_id"])
    op.create_unique_constraint("uq_custom_field_values_inspection", "custom_field_values", ["field_id", "inspection_id"])
    op.drop_constraint("ck_custom_field_values_one_owner", "custom_field_values", type_="check")
    op.create_check_constraint(
        "ck_custom_field_values_one_owner", "custom_field_values", "num_nonnulls(member_id, parcel_id, inspection_id) = 1",
    )

    fields = sa.table(
        "custom_fields", sa.column("id"), sa.column("target"), sa.column("key"), sa.column("label"),
        sa.column("kind"), sa.column("required"), sa.column("position"),
    )
    op.bulk_insert(fields, [
        {"id": str(uuid.uuid4()), "target": "INSPECTION", "key": key, "label": label, "kind": "RATING",
         "required": False, "position": (i + 1) * 10}
        for i, (key, label) in enumerate(CHECKLIST)
    ])


def downgrade() -> None:
    op.execute("DELETE FROM custom_fields WHERE target = 'INSPECTION'")
    op.execute("DELETE FROM custom_field_values WHERE inspection_id IS NOT NULL")
    op.drop_constraint("ck_custom_field_values_one_owner", "custom_field_values", type_="check")
    op.create_check_constraint(
        "ck_custom_field_values_one_owner", "custom_field_values", "(member_id IS NULL) <> (parcel_id IS NULL)",
    )
    op.drop_constraint("uq_custom_field_values_inspection", "custom_field_values", type_="unique")
    op.drop_index("ix_custom_field_values_inspection_id", "custom_field_values")
    op.drop_column("custom_field_values", "inspection_id")
    op.drop_table("inspections")
    op.drop_table("inspection_rounds")
    RATING.drop(op.get_bind(), checkfirst=True)
    # The enum values INSPECTION and RATING stay: Postgres has no DROP VALUE (see 0030).
