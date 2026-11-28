"""Documents sent for an electronic signature (issue #282, ADR 0149).

A SignatureDocument is a template set up in the signing service (DocuSeal)
plus how its fields map to Parcella's member data. A SignatureRequest is one
document sent to one member or applicant: its status, the values the signer
filled in, and where the signed PDF was filed.
"""

import enum
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, Enum as SAEnum, ForeignKey, JSON, String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database import Base
from app.models._common import new_uuid


class SignatureAudience(str, enum.Enum):
    """Who a document can be sent to."""
    MEMBER = "MEMBER"
    APPLICANT = "APPLICANT"
    BOTH = "BOTH"


class SignatureRequestStatus(str, enum.Enum):
    SENT = "SENT"
    COMPLETED = "COMPLETED"
    DECLINED = "DECLINED"
    EXPIRED = "EXPIRED"


class SignatureDocument(Base):
    """A document the board can send: a template in the signing service and
    which of its fields carry which member data (`field_map`: field name ->
    source key, see app/signatures/fields.py). Archived, never deleted: sent
    requests keep pointing at it."""
    __tablename__ = "signature_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    template_id: Mapped[str] = mapped_column(String(100), nullable=False)
    audience: Mapped[SignatureAudience] = mapped_column(SAEnum(SignatureAudience), nullable=False)
    field_map: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    sets_email_consent: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    requests: Mapped[List["SignatureRequest"]] = relationship("SignatureRequest", back_populates="document")

    def offered_to(self, audience: SignatureAudience) -> bool:
        return self.archived_at is None and self.audience in (audience, SignatureAudience.BOTH)


class SignatureRequest(Base):
    """One document sent to one member or applicant. An applicant's requests
    go with the applicant (hard delete and retention purge, ADR 0091/0114);
    at "Assign a parcel" they move to the new member."""
    __tablename__ = "signature_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("signature_documents.id"), nullable=False, index=True
    )
    member_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("members.id", ondelete="CASCADE"), nullable=True, index=True
    )
    applicant_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("applicants.id", ondelete="CASCADE"), nullable=True, index=True
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[SignatureRequestStatus] = mapped_column(
        SAEnum(SignatureRequestStatus), default=SignatureRequestStatus.SENT, nullable=False
    )
    # The signing service's id for the submission (for expiry events and
    # fetching fresh download links).
    provider_submission_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    sent_by_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # What the signer filled in: [{"field": name, "value": str, "source": key or null}].
    returned_values: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    # Source keys whose difference to the member's data was applied or
    # ignored by the board, so it isn't offered again.
    settled_sources: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    # Where the signed files went: [{"kind": "document"|"audit_log",
    # "storage": "CLOUD"|"LOCAL", "folder": str|null, "name": str}].
    files: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    # Sent from a process field (a checkbox ticked when signed); the
    # process may move on by itself then (issue #282 part 2).
    process_field_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("process_fields.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # Set when filing failed (e.g. cloud unreachable): shown to the board.
    filing_error: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)

    document: Mapped["SignatureDocument"] = relationship("SignatureDocument", back_populates="requests")
    member: Mapped[Optional["Member"]] = relationship("Member")  # noqa: F821
    applicant: Mapped[Optional["Applicant"]] = relationship("Applicant")  # noqa: F821
    sent_by: Mapped[Optional["User"]] = relationship("User")  # noqa: F821

    __table_args__ = (
        CheckConstraint("(member_id IS NULL) <> (applicant_id IS NULL)", name="ck_signature_requests_one_subject"),
    )
