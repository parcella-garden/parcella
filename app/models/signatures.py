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
    Boolean, CheckConstraint, DateTime, Enum as SAEnum, ForeignKey, Integer, JSON, String,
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


class SignatureSource(str, enum.Enum):
    """TEMPLATE: a template built by hand in the signing service, fields
    mapped in Parcella (part 1). MARKDOWN: a .md file rendered by Parcella;
    the fields are placed by Parcella on each sending (part 3, ADR 0150)."""
    TEMPLATE = "TEMPLATE"
    MARKDOWN = "MARKDOWN"


class SignatureKind(str, enum.Enum):
    """PERSONAL: one person signs (association law). LEASE: all leaseholders
    of a plot sign one contract, then the board (leasehold law)."""
    PERSONAL = "PERSONAL"
    LEASE = "LEASE"


class SignatureRequestStatus(str, enum.Enum):
    SENT = "SENT"
    COMPLETED = "COMPLETED"
    DECLINED = "DECLINED"
    EXPIRED = "EXPIRED"


class SignatureDocument(Base):
    """A document the board can send: a template in the signing service and
    which of its fields carry which member data (`field_map`: field name ->
    source key, see app/signatures/fields.py). Archive hides it and keeps
    its sendings; delete removes it with all its sendings."""
    __tablename__ = "signature_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    # TEMPLATE: the hand-built template. MARKDOWN: the uploaded master
    # (empty until the first upload is confirmed).
    template_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    source: Mapped[SignatureSource] = mapped_column(
        SAEnum(SignatureSource), default=SignatureSource.TEMPLATE, server_default="TEMPLATE", nullable=False
    )
    kind: Mapped[SignatureKind] = mapped_column(
        SAEnum(SignatureKind), default=SignatureKind.PERSONAL, server_default="PERSONAL", nullable=False
    )
    # MARKDOWN: the .md file in the templates folder (cloud, else local).
    template_file: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    # LEASE: how many leaseholder slots the master reserves.
    max_signers: Mapped[int] = mapped_column(Integer, default=6, server_default="6", nullable=False)
    board_signs: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    # MARKDOWN: where the fields sit on the *uploaded* master, and that
    # version's fingerprint -- the current file may be newer (upload hint).
    layout: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    uploaded_fingerprint: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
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
    # A lease (kind LEASE): the plot; the people are its signers.
    parcel_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("parcels.id", ondelete="CASCADE"), nullable=True, index=True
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
    # MARKDOWN: the per-sending copy of the master in the signing service
    # (archived when the request ends), and the board's (first) address if it
    # signs too; a lease lists every board member in `signers`.
    provider_template_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    board_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    # Set when filing failed (e.g. cloud unreachable): shown to the board.
    filing_error: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)

    document: Mapped["SignatureDocument"] = relationship("SignatureDocument", back_populates="requests")
    member: Mapped[Optional["Member"]] = relationship("Member")  # noqa: F821
    applicant: Mapped[Optional["Applicant"]] = relationship("Applicant")  # noqa: F821
    sent_by: Mapped[Optional["User"]] = relationship("User")  # noqa: F821

    signers: Mapped[List["SignatureSigner"]] = relationship(
        "SignatureSigner", back_populates="request", order_by="SignatureSigner.position",
        cascade="all, delete-orphan",
    )
    parcel: Mapped[Optional["Parcel"]] = relationship("Parcel")  # noqa: F821

    __table_args__ = (
        CheckConstraint("num_nonnulls(member_id, applicant_id, parcel_id) = 1",
                        name="ck_signature_requests_one_subject"),
    )


class SignerRole(str, enum.Enum):
    LEASEHOLDER = "LEASEHOLDER"
    BOARD = "BOARD"


class SignatureSigner(Base):
    """One person signing a lease (issue #282 part 3): a leaseholder (member
    or applicant) or the board. What a leaseholder fills in is kept here and
    goes into their own member record -- for an applicant, at "Assign a
    parcel". An applicant's signer row goes with the applicant (ADR 0091)."""
    __tablename__ = "signature_signers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    request_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("signature_requests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[SignerRole] = mapped_column(SAEnum(SignerRole), nullable=False)
    member_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("members.id", ondelete="SET NULL"), nullable=True, index=True
    )
    applicant_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("applicants.id", ondelete="CASCADE"), nullable=True, index=True
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    status: Mapped[SignatureRequestStatus] = mapped_column(
        SAEnum(SignatureRequestStatus), default=SignatureRequestStatus.SENT, nullable=False
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    returned_values: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    settled_sources: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)

    request: Mapped["SignatureRequest"] = relationship("SignatureRequest", back_populates="signers")
    member: Mapped[Optional["Member"]] = relationship("Member")  # noqa: F821
    applicant: Mapped[Optional["Applicant"]] = relationship("Applicant")  # noqa: F821

    @property
    def document(self):
        return self.request.document
