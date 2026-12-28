"""
Shared insurance business logic, called by both app/routers/insurance.py
(HTML) and app/routers/api_insurance.py (API) -- see ADR 0070. Rules and
reasons: ADR 0162 and docs/module-insurance.md.
"""
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import List, Optional, Set, Tuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.insurance_utils import contract_status, household_grouping
from app.models import (
    Insurance, InsuranceContract, InsuranceContractPerson, InsurancePackage, InsurancePackagePrice,
    InsurancePricingMode,
    Invoice, InvoiceLineItem, MemberParcel, Parcel, ParcelStatus,
)

# Everything contract_status()/contract_lines() read. A missing one is a
# MissingGreenlet crash under the async driver.
CONTRACT_LOAD_OPTIONS = (
    selectinload(InsuranceContract.insurance),
    selectinload(InsuranceContract.package).selectinload(InsurancePackage.prices),
    selectinload(InsuranceContract.persons).selectinload(InsuranceContractPerson.member),
    selectinload(InsuranceContract.parcel).selectinload(Parcel.member_assignments).selectinload(MemberParcel.member),
)

INSURANCE_LOAD_OPTIONS = (selectinload(Insurance.packages).selectinload(InsurancePackage.prices),)

MIN_YEAR, MAX_YEAR = 2000, 2100


class InsuranceError(ValueError):
    """A broken rule. `key` is a translation key under insurance.errors."""

    def __init__(self, key: str, **params):
        super().__init__(key)
        self.key, self.params = key, params


# ---------------------------------------------------------------------------
# Insurances, packages, prices
# ---------------------------------------------------------------------------

async def get_insurances(db: AsyncSession) -> List[Insurance]:
    result = await db.scalars(
        select(Insurance).options(*INSURANCE_LOAD_OPTIONS).order_by(Insurance.sort_order, Insurance.name)
    )
    return list(result.all())


async def default_year(db: AsyncSession) -> int:
    """The newest year with a price, never a past one: next year's prices
    are entered in autumn, and from then on that's the year to work on."""
    newest = await db.scalar(select(func.max(InsurancePackagePrice.year)))
    this_year = date.today().year
    return this_year + 1 if newest is None else max(newest, this_year)


async def available_years(db: AsyncSession, *also: int) -> List[int]:
    """Years for the year pickers, newest first."""
    first_price = await db.scalar(select(func.min(InsurancePackagePrice.year)))
    first_contract = await db.scalar(select(func.min(InsuranceContract.valid_from)))
    this_year = date.today().year
    years = [this_year, this_year + 1, await default_year(db), *also]
    years += [first_price] if first_price else []
    years += [first_contract.year] if first_contract else []
    return list(range(max(years), min(years) - 1, -1))


def _clean_name(name: str) -> str:
    name = name.strip()
    if not name or len(name) > 100:
        raise InsuranceError("invalid_name")
    return name


async def save_insurance(db: AsyncSession, insurance: Optional[Insurance], *, name: str, sort_order: int = 0) -> Insurance:
    if insurance is None:
        insurance = Insurance()
        db.add(insurance)
    insurance.name, insurance.sort_order = _clean_name(name), sort_order
    await db.flush()
    return insurance


async def save_package(
    db: AsyncSession, package: Optional[InsurancePackage], *, name: str, sort_order: int = 0,
    insurance_id: Optional[str] = None,
) -> InsurancePackage:
    if package is None:
        package = InsurancePackage(insurance_id=insurance_id)
        db.add(package)
    package.name, package.sort_order = _clean_name(name), sort_order
    await db.flush()
    return package


async def save_price(
    db: AsyncSession, package_id: str, year: int, *, pricing_mode: InsurancePricingMode,
    amount_eur: Optional[Decimal], additional_person_amount_eur: Optional[Decimal] = None,
) -> InsurancePackagePrice:
    """Sets the package's price from `year` on, and how it's charged. The
    amount per additional person belongs to PER_HOUSEHOLD only."""
    if pricing_mode != InsurancePricingMode.PER_HOUSEHOLD:
        additional_person_amount_eur = None
    elif additional_person_amount_eur is None:
        raise InsuranceError("invalid_amount")
    if not MIN_YEAR <= year <= MAX_YEAR:
        raise InsuranceError("invalid_year")
    for amount in (amount_eur, additional_person_amount_eur):
        # Numeric(8, 2); the comparison is also False for NaN.
        if amount is not None and not (amount.is_finite() and 0 <= amount < 1_000_000):
            raise InsuranceError("invalid_amount")
    if amount_eur is None:
        raise InsuranceError("invalid_amount")
    price = await db.scalar(select(InsurancePackagePrice).where(
        InsurancePackagePrice.package_id == package_id, InsurancePackagePrice.year == year,
    ))
    if price is None:
        price = InsurancePackagePrice(package_id=package_id, year=year)
        db.add(price)
    price.pricing_mode = pricing_mode
    price.amount_eur = amount_eur
    price.additional_person_amount_eur = additional_person_amount_eur
    await db.flush()
    await _check_no_levy_contracts(db, package_id)
    return price


async def delete_price(db: AsyncSession, package: InsurancePackage, year: int) -> None:
    """Removes a year's own price; the one before applies again."""
    for price in package.prices:
        if price.year == year:
            await db.delete(price)
    await db.flush()
    await _check_no_levy_contracts(db, package.id)


async def _check_no_levy_contracts(db: AsyncSession, package_id: str) -> None:
    """All leased parcels pay a levy, so a contract can't cover a year in
    which its package is one. Call after flushing any price or contract."""
    prices = (await db.execute(
        select(InsurancePackagePrice.year, InsurancePackagePrice.pricing_mode)
        .where(InsurancePackagePrice.package_id == package_id).order_by(InsurancePackagePrice.year)
    )).all()
    periods = (await db.execute(
        select(InsuranceContract.valid_from, InsuranceContract.valid_until)
        .where(InsuranceContract.package_id == package_id)
    )).all()
    for i, (year, mode) in enumerate(prices):
        if mode != InsurancePricingMode.GENERAL_LEVY:
            continue
        until = prices[i + 1].year - 1 if i + 1 < len(prices) else MAX_YEAR
        for valid_from, valid_until in periods:
            if valid_from.year <= until and (valid_until is None or valid_until.year >= year):
                raise InsuranceError("levy_has_contracts")


async def get_levies(db: AsyncSession, year: int) -> List[InsurancePackagePrice]:
    """The price of every package that is a general levy in `year`."""
    prices = await db.scalars(
        select(InsurancePackagePrice).where(InsurancePackagePrice.year <= year)
        .options(selectinload(InsurancePackagePrice.package).selectinload(InsurancePackage.insurance))
        .order_by(InsurancePackagePrice.year)
    )
    latest = {p.package_id: p for p in prices}  # like InsurancePackage.price_for()
    levies = [p for p in latest.values() if p.pricing_mode == InsurancePricingMode.GENERAL_LEVY]
    return sorted(levies, key=lambda p: (
        p.package.insurance.sort_order, p.package.insurance.name, p.package.sort_order, p.package.name,
    ))


async def billed_levies(db: AsyncSession) -> Set[Tuple[str, int]]:
    """(package, year) of every levy already on a finalized invoice."""
    return {tuple(row) for row in (await db.execute(
        select(InvoiceLineItem.insurance_levy_package_id, InvoiceLineItem.insurance_year)
        .where(InvoiceLineItem.insurance_levy_package_id.is_not(None)).distinct()
    )).all()}


async def _check_levy_not_billed(db: AsyncSession, package_ids: Set[str]) -> None:
    """Deleting a billed levy would forget that it was billed."""
    if package_ids & {package_id for package_id, _ in await billed_levies(db)}:
        raise InsuranceError("levy_billed")


async def delete_insurance(db: AsyncSession, insurance: Insurance) -> None:
    if await db.scalar(select(InsuranceContract.id).where(InsuranceContract.insurance_id == insurance.id).limit(1)):
        raise InsuranceError("in_use")
    await _check_levy_not_billed(db, {p.id for p in insurance.packages})
    await db.delete(insurance)
    await db.flush()


async def delete_package(db: AsyncSession, package: InsurancePackage) -> None:
    if await db.scalar(select(InsuranceContract.id).where(InsuranceContract.package_id == package.id).limit(1)):
        raise InsuranceError("in_use")
    await _check_levy_not_billed(db, {package.id})
    await db.delete(package)
    await db.flush()


# ---------------------------------------------------------------------------
# Contracts
# ---------------------------------------------------------------------------

async def get_contracts(
    db: AsyncSession, *, parcel_id: Optional[str] = None, contract_id: Optional[str] = None,
    refresh: bool = False,
) -> List[InsuranceContract]:
    """Contracts with everything loaded, by insurance and start date.
    `refresh` re-reads rows this session already holds."""
    query = (
        select(InsuranceContract).join(InsuranceContract.insurance)
        .options(*CONTRACT_LOAD_OPTIONS)
        .order_by(Insurance.sort_order, Insurance.name, InsuranceContract.valid_from)
        .execution_options(populate_existing=refresh)
    )
    if parcel_id:
        query = query.where(InsuranceContract.parcel_id == parcel_id)
    if contract_id:
        query = query.where(InsuranceContract.id == contract_id)
    return list((await db.scalars(query)).all())


async def get_contract(db: AsyncSession, contract_id: str, *, refresh: bool = False) -> Optional[InsuranceContract]:
    return next(iter(await get_contracts(db, contract_id=contract_id, refresh=refresh)), None)


async def billed_years(db: AsyncSession, parcel_id: Optional[str] = None) -> Set[Tuple[str, str, int]]:
    """(parcel, insurance, year) already on a finalized invoice."""
    query = (
        select(Invoice.parcel_id, InvoiceLineItem.insurance_id, InvoiceLineItem.insurance_year)
        .join(InvoiceLineItem, InvoiceLineItem.invoice_id == Invoice.id)
        .where(InvoiceLineItem.insurance_id.is_not(None))
    )
    if parcel_id:
        query = query.where(Invoice.parcel_id == parcel_id)
    return {tuple(row) for row in (await db.execute(query)).all()}


async def _billed_until(db: AsyncSession, parcel_id: str, insurance_id: str) -> int:
    """The last year already billed for this parcel and insurance, or 0."""
    return max((y for _, i, y in await billed_years(db, parcel_id) if i == insurance_id), default=0)


def needs_check(contract: InsuranceContract) -> bool:
    """A tenant was entered after somebody last saved this contract."""
    return any(
        (a.is_current or a.is_upcoming) and a.created_at > contract.reviewed_at
        for a in contract.parcel.member_assignments
    )


async def _set_persons(
    db: AsyncSession, contract: InsuranceContract, household_ids: Optional[List[str]], additional_ids: List[str],
) -> None:
    """Replaces the covered persons. household_ids=None covers the whole
    household found by address (issue #204: opt-out, not opt-in)."""
    assignments = (await db.scalars(
        select(MemberParcel).options(selectinload(MemberParcel.member))
        .where(MemberParcel.parcel_id == contract.parcel_id)
    )).all()
    if household_ids is None:
        household_ids = [m.id for m in household_grouping(assignments)["household"]]
    if not {*household_ids, *additional_ids} <= {a.member_id for a in assignments}:
        raise InsuranceError("person_not_on_parcel")

    existing = (await db.scalars(
        select(InsuranceContractPerson).where(InsuranceContractPerson.contract_id == contract.id)
    )).all()
    for person in existing:
        await db.delete(person)
    await db.flush()
    wanted = {**{m: False for m in household_ids}, **{m: True for m in additional_ids if m not in household_ids}}
    for member_id, is_additional in wanted.items():
        db.add(InsuranceContractPerson(contract_id=contract.id, member_id=member_id, is_additional=is_additional))
    await db.flush()


async def _package(db: AsyncSession, package_id: str) -> InsurancePackage:
    package = await db.get(InsurancePackage, package_id)
    if package is None:
        raise InsuranceError("package_not_found")
    return package


def _check_date(valid_from: date) -> None:
    if not MIN_YEAR <= valid_from.year <= MAX_YEAR:
        raise InsuranceError("invalid_year")


async def _siblings(db: AsyncSession, parcel_id: str, insurance_id: str) -> List[InsuranceContract]:
    """All contracts of a parcel under one insurance. Locks the parcel, so
    two simultaneous saves can't both pass the overlap check."""
    await db.execute(select(Parcel.id).where(Parcel.id == parcel_id).with_for_update())
    return [c for c in await get_contracts(db, parcel_id=parcel_id, refresh=True) if c.insurance_id == insurance_id]


async def create_contract(
    db: AsyncSession, *, parcel_id: str, package_id: str, valid_from: date,
    household_member_ids: Optional[List[str]] = None, additional_person_member_ids: Optional[List[str]] = None,
) -> InsuranceContract:
    """A first contract, or a new one after an earlier one has ended."""
    _check_date(valid_from)
    package = await _package(db, package_id)
    for other in await _siblings(db, parcel_id, package.insurance_id):
        if other.valid_until is None or other.valid_until >= valid_from:
            raise InsuranceError("overlap")
    contract = InsuranceContract(
        parcel_id=parcel_id, package_id=package.id, insurance_id=package.insurance_id, valid_from=valid_from,
    )
    db.add(contract)
    await db.flush()
    await _check_no_levy_contracts(db, package.id)
    await _set_persons(db, contract, household_member_ids, additional_person_member_ids or [])
    return await get_contract(db, contract.id, refresh=True)


async def correct_contract(
    db: AsyncSession, contract: InsuranceContract, *, package_id: str, valid_from: date,
    household_member_ids: List[str], additional_person_member_ids: List[str],
) -> InsuranceContract:
    """Edits a contract in place. Its package and start date are fixed once
    it's been billed: from then on only change_contract() applies."""
    if (package_id, valid_from) != (contract.package_id, contract.valid_from):
        _check_date(valid_from)
        if await _billed_until(db, contract.parcel_id, contract.insurance_id) >= contract.valid_from.year:
            raise InsuranceError("already_billed")
        if (await _package(db, package_id)).insurance_id != contract.insurance_id:
            raise InsuranceError("wrong_insurance")
        if contract.valid_until and valid_from > contract.valid_until:
            raise InsuranceError("overlap")
        for other in await _siblings(db, contract.parcel_id, contract.insurance_id):
            if other.valid_from < contract.valid_from and other.valid_until >= valid_from:
                raise InsuranceError("overlap")
        contract.package_id, contract.valid_from = package_id, valid_from
    contract.reviewed_at = datetime.now(timezone.utc)
    await db.flush()
    await _check_no_levy_contracts(db, contract.package_id)
    await _set_persons(db, contract, household_member_ids, additional_person_member_ids)
    return await get_contract(db, contract.id, refresh=True)


async def change_contract(
    db: AsyncSession, contract: InsuranceContract, *, from_year: int, package_id: Optional[str],
) -> InsuranceContract:
    """Another package, or none, from 1 January of `from_year`. Never
    within a year: the year begun has been paid for. Returns the contract
    that applies from then on, or the ended one."""
    if not MIN_YEAR <= from_year <= MAX_YEAR:
        raise InsuranceError("invalid_year")
    await _siblings(db, contract.parcel_id, contract.insurance_id)  # lock and reload
    if contract.valid_until is not None:
        raise InsuranceError("already_ended")
    if from_year <= contract.valid_from.year:
        raise InsuranceError("change_too_early")
    if await _billed_until(db, contract.parcel_id, contract.insurance_id) >= from_year:
        raise InsuranceError("already_billed")
    if package_id and (await _package(db, package_id)).insurance_id != contract.insurance_id:
        raise InsuranceError("wrong_insurance")

    contract.valid_until = date(from_year - 1, 12, 31)
    contract.reviewed_at = datetime.now(timezone.utc)
    await db.flush()
    if not package_id:
        return contract
    on_parcel = {a.member_id for a in contract.parcel.member_assignments}
    persons = [p for p in contract.persons if p.member_id in on_parcel]
    return await create_contract(
        db, parcel_id=contract.parcel_id, package_id=package_id, valid_from=date(from_year, 1, 1),
        household_member_ids=[p.member_id for p in persons if not p.is_additional] if persons else None,
        additional_person_member_ids=[p.member_id for p in persons if p.is_additional],
    )


async def reopen_contract(db: AsyncSession, contract: InsuranceContract) -> None:
    """Takes back an ending, as long as no later contract follows."""
    siblings = await _siblings(db, contract.parcel_id, contract.insurance_id)
    if siblings[-1].id != contract.id:
        raise InsuranceError("overlap")
    contract.valid_until = None
    await db.flush()
    await _check_no_levy_contracts(db, contract.package_id)


async def delete_contract(db: AsyncSession, contract: InsuranceContract) -> None:
    """Only for mistakes: once billed, a contract is ended, not deleted
    (ADR 0005). Deleting a change lets the contract before it carry on."""
    if await _billed_until(db, contract.parcel_id, contract.insurance_id) >= contract.valid_from.year:
        raise InsuranceError("already_billed")
    siblings = await _siblings(db, contract.parcel_id, contract.insurance_id)
    previous = [c for c in siblings if c.valid_from < contract.valid_from]
    if previous and siblings[-1].id == contract.id and (contract.valid_from - previous[-1].valid_until).days == 1:
        previous[-1].valid_until = None
        await db.flush()
        await _check_no_levy_contracts(db, previous[-1].package_id)
    await db.delete(contract)
    await db.flush()


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

async def get_evaluation(
    db: AsyncSession, year: int, *, insurance_id: Optional[str] = None, package_id: Optional[str] = None,
    additional_persons: Optional[str] = None,
) -> List[dict]:
    """contract_status() of every contract covering `year`, by parcel.
    additional_persons: "with"/"without", anything else means no filter."""
    rows = [
        contract_status(c, year) for c in await get_contracts(db)
        if c.covers_year(year) and c.parcel.status != ParcelStatus.DELETED
    ]
    if insurance_id:
        rows = [r for r in rows if r["contract"].insurance_id == insurance_id]
    if package_id:
        rows = [r for r in rows if r["contract"].package_id == package_id]
    if additional_persons in ("with", "without"):
        rows = [r for r in rows if not r["flat"] and bool(r["additional"]) == (additional_persons == "with")]
    return sorted(rows, key=lambda r: r["contract"].parcel.plot_number)
