"""
Helper functions for the insurance module: cost calculation and
household detection (same address = automatically co-insured).
"""
from datetime import date
from decimal import Decimal
from typing import List, Optional, Tuple

from app.i18n import translate
from app.models import InsuranceContract, InsurancePricingMode, Member, MemberParcel


def _normalized_address(member: Member) -> tuple:
    """Normalized address for household comparison (whitespace/case-tolerant)."""
    return (
        (member.street or "").strip().lower(),
        (member.postal_code or "").strip().lower(),
        (member.city or "").strip().lower(),
    )


def household_grouping(assignments: List[MemberParcel]) -> dict:
    """
    Splits a parcel's current residents into "in the household" (share
    an address) and "external" (differing or missing address).

    Deliberately WITHOUT anchoring on a single "primary person" -- the
    main-tenant/co-tenant concept was removed (see migration
    0022_remove_tenant_role): the board treats every resident of a
    parcel as equally liable, regardless of who signed first. Instead,
    residents are grouped among themselves by address; the LARGEST
    group sharing an address is treated as the automatically
    co-insured household, and everyone else (differing address, or a
    single person with no match) as "external" (optionally insurable
    for an extra fee).

    Returns: {"household": [Member, ...], "external": [Member, ...]}
    An empty address (all fields empty) does NOT count as a match, to
    avoid false groupings from missing address data -- even if several
    residents happen to all have an empty address, they therefore do
    NOT form a shared household group.

    Filters on Member.deleted_at/member_until in addition to
    MemberParcel.is_current -- deliberately "current today", unlike the
    work-hours evaluation, which counts every tenancy in the evaluated
    year (ADR 0092; don't align the two). This used to only feed an
    informational display list, where a stale soft-deleted/departed
    member showing up was cosmetic; now create_contract()
    (app/services/insurance.py) also uses this to seed real
    InsuranceContractPerson billing rows, so the same
    "still actually around" check other evaluators already apply here
    matters for real money, not just display.
    """
    current = [
        a.member for a in assignments
        if a.is_current
        and a.member.deleted_at is None
        and (a.member.member_until is None or a.member.member_until >= date.today())
    ]
    if not current:
        return {"household": [], "external": []}

    # Single-resident special case: with exactly one person there's
    # nobody to compare against -- that person trivially counts as the
    # household, regardless of whether an address is on file.
    if len(current) == 1:
        return {"household": current, "external": []}

    # Group by normalized address; empty addresses explicitly stay
    # ungrouped (each on its own).
    groups: dict = {}
    unmatched: list = []
    for m in current:
        addr = _normalized_address(m)
        if addr == ("", "", ""):
            unmatched.append(m)
            continue
        groups.setdefault(addr, []).append(m)

    # The largest address group (with at least one person) is the
    # household. In case of a tie: the first one found (stable query
    # order) -- there's no substantive basis for preferring one group
    # over another.
    if groups:
        household = max(groups.values(), key=len)
    else:
        household = []

    household_ids = {m.id for m in household}
    external = [m for m in current if m.id not in household_ids]

    return {"household": household, "external": external}


def covered_persons(contract: InsuranceContract, year: int) -> Tuple[int, int]:
    """(household members, additional persons) of a contract who count in
    `year`. Contracts carry on by themselves, so somebody who has left the
    parcel or the association since must drop out by themselves too."""
    first, last = date(year, 1, 1), date(year, 12, 31)
    on_parcel = {
        a.member_id for a in contract.parcel.member_assignments
        if (a.assigned_from is None or a.assigned_from <= last)
        # assigned_until is the first day without the parcel (MemberParcel.is_current)
        and (a.assigned_until is None or a.assigned_until > first)
        and a.member.deleted_at is None
        and (a.member.member_until is None or a.member.member_until >= first)
    }
    counted = [p for p in contract.persons if p.member_id in on_parcel]
    additional = sum(1 for p in counted if p.is_additional)
    return len(counted) - additional, additional


def contract_status(contract: InsuranceContract, year: int) -> dict:
    """What a contract costs in `year`, and what that's made of.

    `insured` is False when only persons outside the household are
    covered: that isn't an insured parcel (issue #208). `price` is None
    when the package has no price for the year or any earlier one."""
    price = contract.package.price_for(year)
    mode = price.pricing_mode if price else None
    household, additional = covered_persons(contract, year)
    flat = mode not in (InsurancePricingMode.FIXED_PER_PERSON, InsurancePricingMode.PER_HOUSEHOLD)
    # How many times the base amount is charged.
    units = {
        InsurancePricingMode.FIXED_PER_PARCEL: 1,
        InsurancePricingMode.FIXED_PER_PERSON: household + additional,
        InsurancePricingMode.PER_HOUSEHOLD: 1 if household else 0,
    }.get(mode, 0)
    base = Decimal(str(price.amount_eur)) * units if price else Decimal("0")
    extra = Decimal("0")
    if mode == InsurancePricingMode.PER_HOUSEHOLD:
        extra = Decimal(str(price.additional_person_amount_eur)) * additional
    return {
        "contract": contract, "price": price, "flat": flat,
        "household": household, "additional": 0 if flat else additional,
        "insured": flat or household > 0,
        "units": units, "base": base, "extra": extra, "total": base + extra,
    }


def contract_lines(contract: InsuranceContract, year: int, language: str) -> List[Tuple[str, int, Decimal]]:
    """A contract's cost in `year` as (label, quantity, unit price) lines, so the
    recipient sees insurance, year and package for each part (issue #93)."""
    status = contract_status(contract, year)
    if status["price"] is None:
        return []
    lines = []
    if status["units"]:
        lines.append((
            translate("finances.pdf.insurance_line", language,
                      insurance=contract.insurance.name, year=year, package=contract.package.name),
            status["units"], Decimal(str(status["price"].amount_eur)),
        ))
    if status["additional"] and status["price"].pricing_mode == InsurancePricingMode.PER_HOUSEHOLD:
        lines.append((
            translate("finances.pdf.insurance_line_additional", language,
                      insurance=contract.insurance.name, year=year, n=status["additional"]),
            1, status["extra"],
        ))
    return lines
