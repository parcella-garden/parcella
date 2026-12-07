"""Parcel inspections: the board's regular check-ups of the plots (issue #469, ADR 0154).

The checklist itself is custom fields with target INSPECTION; their values
hang off the inspection via CustomFieldValue.inspection_id.
"""

import enum
from datetime import date, datetime
from typing import List, Optional

from sqlalchemy import Boolean, Date, DateTime, Enum as SAEnum, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database import Base
from app.models._common import new_uuid


class InspectionRating(str, enum.Enum):
    """Traffic light; the same three words a RATING custom field stores."""
    RED = "RED"
    YELLOW = "YELLOW"
    GREEN = "GREEN"


class InspectionRound(Base):
    """A walk over the plots ("Spring walk 2027"); shows which plots are still open."""
    __tablename__ = "inspection_rounds"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    planned_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    inspections: Mapped[List["Inspection"]] = relationship("Inspection", back_populates="round")


class Inspection(Base):
    """One plot checked on one day. A plot is checked at most once per round."""
    __tablename__ = "inspections"
    __table_args__ = (UniqueConstraint("round_id", "parcel_id", name="uq_inspections_round_parcel"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    round_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("inspection_rounds.id", ondelete="SET NULL"), nullable=True, index=True
    )
    parcel_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("parcels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    inspected_on: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    inspectors: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    # None = not recorded.
    member_present: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    seen_inside: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    overall: Mapped[Optional[InspectionRating]] = mapped_column(SAEnum(InspectionRating), nullable=True, index=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    round: Mapped[Optional["InspectionRound"]] = relationship("InspectionRound", back_populates="inspections")
    parcel: Mapped["Parcel"] = relationship("Parcel")  # noqa: F821
