"""Contact persons for a member: external contacts with the built-in tag

Revision ID: 0148_contact_persons
Revises: 0147_applicant_custom_fields
Create Date: 2026-12-27

Issue #540, ADR 0161. Adds the link table and the system tag "Contact
person". A tag that already has one of its names becomes the system tag.
"""
import json
import uuid
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0148_contact_persons"
down_revision: Union[str, None] = "0147_applicant_custom_fields"
branch_labels = None
depends_on = None

TAG_NAME = "Contact person"
TRANSLATIONS = {
    "en": TAG_NAME, "de": "Kontaktperson", "pl": "Osoba kontaktowa", "cs": "Kontaktní osoba",
    "sk": "Kontaktná osoba", "fr": "Personne de contact", "nl": "Contactpersoon",
}


def upgrade() -> None:
    op.create_table(
        "member_contacts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("member_id", sa.String(36), sa.ForeignKey("members.id", ondelete="CASCADE"), nullable=False),
        sa.Column("contact_id", sa.String(36), sa.ForeignKey("external_contacts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("remark", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("member_id", "contact_id", name="uq_member_contacts"),
    )
    op.create_index("ix_member_contacts_contact_id", "member_contacts", ["contact_id"])
    op.add_column("external_contact_tags", sa.Column("system_key", sa.String(50), nullable=True))
    op.create_unique_constraint("uq_external_contact_tags_system_key", "external_contact_tags", ["system_key"])

    bind = op.get_bind()
    names = {name.lower() for name in TRANSLATIONS.values()}
    existing = next((
        tag_id for tag_id, name in bind.execute(sa.text("SELECT id, name FROM external_contact_tags ORDER BY created_at"))
        if name.lower() in names
    ), None)
    if existing:
        bind.execute(
            sa.text("UPDATE external_contact_tags SET system_key = 'contact_person' WHERE id = :id"), {"id": existing},
        )
    else:
        bind.execute(
            sa.text(
                "INSERT INTO external_contact_tags (id, name, translations, system_key) "
                "VALUES (:id, :name, CAST(:translations AS json), 'contact_person')"
            ),
            {"id": str(uuid.uuid4()), "name": TAG_NAME, "translations": json.dumps(TRANSLATIONS)},
        )


def downgrade() -> None:
    # The tag itself stays, as an ordinary one.
    op.drop_constraint("uq_external_contact_tags_system_key", "external_contact_tags", type_="unique")
    op.drop_column("external_contact_tags", "system_key")
    op.drop_table("member_contacts")
