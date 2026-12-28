"""Insurance: freely configurable insurances, packages and contracts (ADR 0162)."""

import enum
from datetime import date, datetime, timezone
from typing import List, Optional
from sqlalchemy import String, Integer, Boolean, Date, DateTime, Enum as SAEnum, Numeric, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database import Base
from app.models._common import new_uuid


class InsurancePricingMode(str, enum.Enum):
    """How a package is charged. The first three need a contract per
    parcel. GENERAL_LEVY needs none: amount_eur is the total, split evenly
    across all leased parcels, like InvoicePricingMode.GENERAL_LEVY."""
    FIXED_PER_PARCEL = "fixed_per_parcel"
    FIXED_PER_PERSON = "fixed_per_person"
    PER_HOUSEHOLD = "per_household"
    GENERAL_LEVY = "general_levy"


class Insurance(Base):
    """An insurance the association offers, e.g. "Accident insurance"."""
    __tablename__ = "insurances"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    packages: Mapped[List["InsurancePackage"]] = relationship(
        "InsurancePackage", back_populates="insurance", cascade="all, delete-orphan",
        order_by="(InsurancePackage.sort_order, InsurancePackage.name)",
    )

    def __repr__(self) -> str:
        return f"<Insurance {self.name}>"


class InsurancePackage(Base):
    """A selectable package of an insurance. It stays the same row across
    years, so contracts carry on; only its price changes per year."""
    __tablename__ = "insurance_packages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    insurance_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("insurances.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    insurance: Mapped["Insurance"] = relationship("Insurance", back_populates="packages")
    prices: Mapped[List["InsurancePackagePrice"]] = relationship(
        "InsurancePackagePrice", back_populates="package", cascade="all, delete-orphan",
        order_by="InsurancePackagePrice.year",
    )

    def price_for(self, year: int) -> Optional["InsurancePackagePrice"]:
        """The price for `year`: its own, else the latest earlier one."""
        return max((p for p in self.prices if p.year <= year), key=lambda p: p.year, default=None)

    def __repr__(self) -> str:
        return f"<InsurancePackage {self.name}>"


class InsurancePackagePrice(Base):
    """A package's price from `year` on, until a later year has its own.

    additional_person_amount_eur is only set for PER_HOUSEHOLD: amount_eur
    covers the household, and this is added per person outside it."""
    __tablename__ = "insurance_package_prices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    package_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("insurance_packages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    pricing_mode: Mapped[InsurancePricingMode] = mapped_column(
        SAEnum(InsurancePricingMode), default=InsurancePricingMode.FIXED_PER_PARCEL, nullable=False
    )
    amount_eur: Mapped[float] = mapped_column(Numeric(8, 2), nullable=False)
    additional_person_amount_eur: Mapped[Optional[float]] = mapped_column(Numeric(8, 2), nullable=True)

    package: Mapped["InsurancePackage"] = relationship("InsurancePackage", back_populates="prices")

    __table_args__ = (
        UniqueConstraint("package_id", "year", name="uq_insurance_package_price_year"),
    )


class InsuranceContract(Base):
    """One parcel's cover under one insurance, from valid_from until
    valid_until (open = carries on every year). Changing the package ends
    this row on 31 December and starts a new one on 1 January."""
    __tablename__ = "insurance_contracts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    parcel_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("parcels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # No cascade from the package side: one with contracts can't be deleted.
    package_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("insurance_packages.id"), nullable=False, index=True
    )
    # Repeats package.insurance_id, for the unique constraint and queries.
    insurance_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("insurances.id"), nullable=False, index=True
    )
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_until: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    # Last time somebody saved the contract. Tenants entered after that
    # put the "please check" mark on it.
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    parcel: Mapped["Parcel"] = relationship("Parcel")
    insurance: Mapped["Insurance"] = relationship("Insurance")
    package: Mapped["InsurancePackage"] = relationship("InsurancePackage")
    persons: Mapped[List["InsuranceContractPerson"]] = relationship(
        "InsuranceContractPerson", back_populates="contract", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("parcel_id", "insurance_id", "valid_from", name="uq_insurance_contract_start"),
    )

    def covers_year(self, year: int) -> bool:
        return self.valid_from.year <= year and (self.valid_until is None or self.valid_until.year >= year)

    def __repr__(self) -> str:
        return f"<InsuranceContract {self.parcel_id} {self.package_id} {self.valid_from}>"


class InsuranceContractPerson(Base):
    """A person covered by a contract: a household member (covered by the
    base price, unticked individually, issue #204) or an additional
    person outside the household (charged per head)."""
    __tablename__ = "insurance_contract_persons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    contract_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("insurance_contracts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    member_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("members.id", ondelete="CASCADE"), nullable=False, index=True
    )
    is_additional: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    contract: Mapped["InsuranceContract"] = relationship("InsuranceContract", back_populates="persons")
    member: Mapped["Member"] = relationship("Member")

    __table_args__ = (
        UniqueConstraint("contract_id", "member_id", name="uq_insurance_contract_person"),
    )
