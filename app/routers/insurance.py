"""
Insurance module router: configuration (insurances, packages, prices),
contracts per parcel, evaluation. Rules live in app/services/insurance.py.
"""
import csv
import io
import urllib.parse
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Annotated, Optional

from fastapi import APIRouter, Request, Form, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.csv_utils import csv_safe
from app.database import get_db
from app.i18n import t_for
from app.insurance_utils import contract_status, household_grouping
from app.models import (
    Insurance, InsuranceContract, InsurancePackage, InsurancePricingMode, MemberParcel, Parcel, ParcelStatus,
)
from app.module_flags import require_module
from app.permissions import require_permission
from app.services import insurance as service
from app.templating import templates

router = APIRouter(
    prefix="/insurance",
    tags=["insurance"],
    dependencies=[Depends(require_module("insurance"))],
)

YearQuery = Annotated[Optional[int], Query(ge=service.MIN_YEAR, le=service.MAX_YEAR)]


def _parse_decimal(value: str) -> Optional[Decimal]:
    """None for an empty field; an InsuranceError for anything unreadable,
    rather than quietly saving a price of 0."""
    value = value.strip().replace(",", ".")
    if not value:
        return None
    try:
        return Decimal(value)
    except InvalidOperation:
        raise service.InsuranceError("invalid_amount")


async def _save(request: Request, db: AsyncSession, url: str, action) -> RedirectResponse:
    """Awaits `action`, commits, goes back to `url`. A broken rule rolls
    back and shows its message there instead."""
    try:
        await action
        await db.commit()
    except service.InsuranceError as e:
        await db.rollback()
        message = t_for(request, f"insurance.errors.{e.key}", **e.params)
        url += ("&" if "?" in url else "?") + "error=" + urllib.parse.quote(message)
    return RedirectResponse(url, status_code=302)


async def _get_or_404(db: AsyncSession, model, object_id: str, *options):
    obj = await db.scalar(select(model).options(*options).where(model.id == object_id))
    if obj is None:
        raise HTTPException(status_code=404)
    return obj


# ---------------------------------------------------------------------------
# Overview
# ---------------------------------------------------------------------------

@router.get("/", response_class=HTMLResponse)
async def insurance_overview(request: Request, year: YearQuery = None, db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, "insurance", "read")
    year = year or await service.default_year(db)

    insurances = await service.get_insurances(db)
    rows = await service.get_evaluation(db, year)
    levies = await service.get_levies(db, year)
    levy_totals = {i.id: [p.amount_eur for p in levies if p.package.insurance_id == i.id] for i in insurances}
    stats = [{
        "insurance": insurance,
        # A parcel where only outside persons are covered isn't insured (issue #208).
        "count": sum(1 for r in rows if r["contract"].insurance_id == insurance.id and r["insured"]),
        "levy": bool(levy_totals[insurance.id]),
        "total": sum((r["total"] for r in rows if r["contract"].insurance_id == insurance.id), Decimal("0"))
        + sum(levy_totals[insurance.id]),
    } for insurance in insurances]

    return templates.TemplateResponse(request, "insurance/overview.html", {
        "request": request, "user": user, "year": year,
        "available_years": await service.available_years(db, year),
        "stats": stats,
        "check_count": len({r["contract"].parcel_id for r in rows if service.needs_check(r["contract"])}),
        "unpriced": [r for r in rows if r["price"] is None],
    })


# ---------------------------------------------------------------------------
# Configuration: insurances, packages, prices
# ---------------------------------------------------------------------------

@router.get("/configuration", response_class=HTMLResponse)
async def configuration_page(
    request: Request, year: YearQuery = None, error: Optional[str] = None, db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, "insurance", "read")
    year = year or await service.default_year(db)
    return templates.TemplateResponse(request, "insurance/configuration.html", {
        "request": request, "user": user, "year": year, "error": error,
        "available_years": await service.available_years(db, year),
        "insurances": await service.get_insurances(db), "pricing_modes": list(InsurancePricingMode),
    })


def _configuration_url(year: int) -> str:
    return f"/insurance/configuration?year={year}"


@router.post("/configuration/insurances/new")
async def insurance_create(
    request: Request, year: int = Form(...), name: str = Form(...), sort_order: int = Form(0),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "insurance", "write")
    return await _save(request, db, _configuration_url(year),
                       service.save_insurance(db, None, name=name, sort_order=sort_order))


@router.post("/configuration/insurances/{insurance_id}/edit")
async def insurance_update(
    insurance_id: str, request: Request, year: int = Form(...), name: str = Form(...), sort_order: int = Form(0),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "insurance", "write")
    insurance = await _get_or_404(db, Insurance, insurance_id)
    return await _save(request, db, _configuration_url(year),
                       service.save_insurance(db, insurance, name=name, sort_order=sort_order))


@router.post("/configuration/insurances/{insurance_id}/delete")
async def insurance_delete(
    insurance_id: str, request: Request, year: int = Form(...), db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "insurance", "delete")
    insurance = await _get_or_404(db, Insurance, insurance_id, *service.INSURANCE_LOAD_OPTIONS)
    return await _save(request, db, _configuration_url(year), service.delete_insurance(db, insurance))


async def _save_package_with_price(
    db: AsyncSession, package: Optional[InsurancePackage], year: int, mode: InsurancePricingMode,
    amount: str, additional: str, **fields,
) -> None:
    amount_eur = _parse_decimal(amount)
    additional_eur = _parse_decimal(additional) if mode == InsurancePricingMode.PER_HOUSEHOLD else None
    applies = package.price_for(year) if package else None
    package = await service.save_package(db, package, **fields)
    # Saving a name only mustn't pin an inherited price to this year.
    if applies is None or (
        applies.pricing_mode, applies.amount_eur, applies.additional_person_amount_eur,
    ) != (mode, amount_eur, additional_eur):
        await service.save_price(
            db, package.id, year, pricing_mode=mode, amount_eur=amount_eur, additional_person_amount_eur=additional_eur,
        )


@router.post("/configuration/insurances/{insurance_id}/packages/new")
async def package_create(
    insurance_id: str, request: Request, year: int = Form(...), name: str = Form(...),
    pricing_mode: InsurancePricingMode = Form(...), amount_eur: str = Form(""),
    additional_person_amount_eur: str = Form(""), sort_order: int = Form(0),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "insurance", "write")
    await _get_or_404(db, Insurance, insurance_id)
    return await _save(request, db, _configuration_url(year), _save_package_with_price(
        db, None, year, pricing_mode, amount_eur, additional_person_amount_eur,
        insurance_id=insurance_id, name=name, sort_order=sort_order,
    ))


@router.post("/configuration/packages/{package_id}/edit")
async def package_update(
    package_id: str, request: Request, year: int = Form(...), name: str = Form(...),
    pricing_mode: InsurancePricingMode = Form(...), amount_eur: str = Form(""),
    additional_person_amount_eur: str = Form(""), sort_order: int = Form(0),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "insurance", "write")
    package = await _get_or_404(db, InsurancePackage, package_id, selectinload(InsurancePackage.prices))
    return await _save(request, db, _configuration_url(year), _save_package_with_price(
        db, package, year, pricing_mode, amount_eur, additional_person_amount_eur, name=name, sort_order=sort_order,
    ))


@router.post("/configuration/packages/{package_id}/delete")
async def package_delete(
    package_id: str, request: Request, year: int = Form(...), db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "insurance", "delete")
    package = await _get_or_404(db, InsurancePackage, package_id, selectinload(InsurancePackage.prices))
    return await _save(request, db, _configuration_url(year), service.delete_package(db, package))


@router.post("/configuration/packages/{package_id}/delete-price")
async def price_delete(
    package_id: str, request: Request, year: int = Form(...), db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "insurance", "delete")
    package = await _get_or_404(db, InsurancePackage, package_id, selectinload(InsurancePackage.prices))
    return await _save(request, db, _configuration_url(year), service.delete_price(db, package, year))


# ---------------------------------------------------------------------------
# Parcels: list, detail/edit
# ---------------------------------------------------------------------------

# Terminated parcels stay in: ending a lease doesn't cancel the external
# insurance contract (issue #207). Shared with the detail page's
# Previous/Next lookup (issue #203), so the two can't drift apart.
_PARCELS_QUERY = select(Parcel).where(
    Parcel.status.in_((ParcelStatus.ACTIVE, ParcelStatus.TERMINATED))
).order_by(Parcel.plot_number)


def _matches(cells: dict, cover: str) -> bool:
    """`cover` is "any:<insurance>", "none:<insurance>" or "package:<package>"."""
    kind, _, object_id = cover.partition(":")
    if kind == "any":
        return object_id in cells
    if kind == "none":
        return object_id not in cells
    if kind == "package":
        return any(r["contract"].package_id == object_id for r in cells.values())
    return True


@router.get("/parcels", response_class=HTMLResponse)
async def insurance_parcels_list(
    request: Request,
    year: YearQuery = None,
    cover: str = "",
    check: bool = False,
    sort: str = "",
    db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, "insurance", "read")
    year = year or await service.default_year(db)
    insurances = await service.get_insurances(db)

    by_parcel: dict = {}
    for r in await service.get_evaluation(db, year):
        by_parcel.setdefault(r["contract"].parcel_id, {})[r["contract"].insurance_id] = r

    rows = []
    for parcel in (await db.scalars(_PARCELS_QUERY)).all():
        cells = by_parcel.get(parcel.id, {})
        needs_check = any(service.needs_check(r["contract"]) for r in cells.values())
        if _matches(cells, cover) and (needs_check or not check):
            rows.append({
                "parcel": parcel, "cells": cells, "needs_check": needs_check,
                "total": sum((r["total"] for r in cells.values()), Decimal("0")),
            })

    # Sorting (issue #209): "col" for ascending, "-col" for descending.
    sort_columns = {"parcel": lambda r: r["parcel"].plot_number, "total_cost": lambda r: r["total"]}
    sort_key = sort.removeprefix("-")
    if sort_key in sort_columns:
        rows.sort(key=sort_columns[sort_key], reverse=sort.startswith("-"))

    return templates.TemplateResponse(request, "insurance/parcels_list.html", {
        "request": request, "user": user, "year": year,
        "available_years": await service.available_years(db, year),
        "insurances": insurances, "levies": await service.get_levies(db, year), "rows": rows, "cover": cover, "check": check, "sort": sort,
        "counts": {
            i.id: sum(1 for r in rows if i.id in r["cells"] and r["cells"][i.id]["insured"]) for i in insurances
        },
        "total_cost": sum((r["total"] for r in rows), Decimal("0")),
    })


@router.get("/parcels/{parcel_id}", response_class=HTMLResponse)
async def insurance_detail(
    parcel_id: str, request: Request, year: YearQuery = None, error: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, "insurance", "read")
    year = year or await service.default_year(db)

    parcel = await db.scalar(
        select(Parcel)
        .options(selectinload(Parcel.member_assignments).selectinload(MemberParcel.member))
        .where(Parcel.id == parcel_id)
    )
    if not parcel:
        raise HTTPException(status_code=404, detail=t_for(request, "insurance.errors.parcel_not_found"))

    grouping = household_grouping(parcel.member_assignments)
    billed = await service.billed_years(db, parcel_id)
    contracts = await service.get_contracts(db, parcel_id=parcel_id)
    levies = await service.get_levies(db, year)
    cards = []
    for insurance in await service.get_insurances(db):
        own = [c for c in contracts if c.insurance_id == insurance.id]
        billed_until = max((y for _, i, y in billed if i == insurance.id), default=0)
        cards.append({
            "insurance": insurance,
            "levies": [p for p in levies if p.package.insurance_id == insurance.id],
            "contracts": [{
                "contract": c,
                # The year shown, or the nearest one the contract covers.
                "status": contract_status(c, max(c.valid_from.year, min(year, c.valid_until.year if c.valid_until else year))),
                "billed": billed_until >= c.valid_from.year,
                "needs_check": service.needs_check(c),
                "covered": {p.member_id for p in c.persons},
                "is_last": c is own[-1],
            } for c in own],
            "can_create": not own or own[-1].valid_until is not None,
            "new_from": date(max(year, own[-1].valid_until.year + 1) if own and own[-1].valid_until else year, 1, 1),
            "change_year": max(date.today().year, own[-1].valid_from.year, billed_until) + 1 if own else None,
        })
    total = sum((contract_status(c, year)["total"] for c in contracts if c.covers_year(year)), Decimal("0"))

    ordered_ids = (await db.scalars(_PARCELS_QUERY.with_only_columns(Parcel.id))).all()
    idx = ordered_ids.index(parcel_id) if parcel_id in ordered_ids else None

    return templates.TemplateResponse(request, "insurance/detail.html", {
        "request": request, "user": user, "year": year, "error": error,
        "parcel": parcel, "cards": cards, "total": total,
        "household": grouping["household"], "external": grouping["external"],
        "prev_parcel_id": ordered_ids[idx - 1] if idx else None,
        "next_parcel_id": ordered_ids[idx + 1] if idx is not None and idx + 1 < len(ordered_ids) else None,
    })


def _detail_url(parcel_id: str, year: int) -> str:
    return f"/insurance/parcels/{parcel_id}?year={year}"


async def _contract_or_404(db: AsyncSession, contract_id: str) -> InsuranceContract:
    contract = await service.get_contract(db, contract_id)
    if contract is None:
        raise HTTPException(status_code=404)
    return contract


@router.post("/parcels/{parcel_id}/contracts/new")
async def contract_create(
    parcel_id: str, request: Request, year: int = Form(...),
    package_id: str = Form(...), valid_from: date = Form(...),
    household_members: list[str] = Form([]), additional_persons: list[str] = Form([]),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "insurance", "write")
    await _get_or_404(db, Parcel, parcel_id)
    return await _save(request, db, _detail_url(parcel_id, year), service.create_contract(
        db, parcel_id=parcel_id, package_id=package_id, valid_from=valid_from,
        household_member_ids=household_members, additional_person_member_ids=additional_persons,
    ))


@router.post("/contracts/{contract_id}/save")
async def contract_save(
    contract_id: str, request: Request, year: int = Form(...),
    package_id: str = Form(...), valid_from: date = Form(...),
    household_members: list[str] = Form([]), additional_persons: list[str] = Form([]),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "insurance", "write")
    contract = await _contract_or_404(db, contract_id)
    return await _save(request, db, _detail_url(contract.parcel_id, year), service.correct_contract(
        db, contract, package_id=package_id, valid_from=valid_from,
        household_member_ids=household_members, additional_person_member_ids=additional_persons,
    ))


@router.post("/contracts/{contract_id}/change")
async def contract_change(
    contract_id: str, request: Request, year: int = Form(...),
    from_year: int = Form(...), package_id: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "insurance", "write")
    contract = await _contract_or_404(db, contract_id)
    return await _save(request, db, _detail_url(contract.parcel_id, year), service.change_contract(
        db, contract, from_year=from_year, package_id=package_id or None,
    ))


@router.post("/contracts/{contract_id}/reopen")
async def contract_reopen(
    contract_id: str, request: Request, year: int = Form(...), db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "insurance", "write")
    contract = await _contract_or_404(db, contract_id)
    return await _save(request, db, _detail_url(contract.parcel_id, year), service.reopen_contract(db, contract))


@router.post("/contracts/{contract_id}/delete")
async def contract_delete(
    contract_id: str, request: Request, year: int = Form(...), db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "insurance", "delete")
    contract = await _contract_or_404(db, contract_id)
    return await _save(request, db, _detail_url(contract.parcel_id, year), service.delete_contract(db, contract))


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------

async def _evaluation_levies(
    db: AsyncSession, year: int, insurance_id: str, package_id: str, additional_persons: str,
) -> list:
    """Levies matching the page's filters; they know no persons."""
    return [] if additional_persons else [
        p for p in await service.get_levies(db, year)
        if insurance_id in ("", p.package.insurance_id) and package_id in ("", p.package_id)
    ]


@router.get("/evaluation", response_class=HTMLResponse)
async def insurance_evaluation(
    request: Request, year: YearQuery = None, insurance_id: str = "", package_id: str = "",
    additional_persons: str = "", db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, "insurance", "read")
    year = year or await service.default_year(db)
    rows = await service.get_evaluation(
        db, year, insurance_id=insurance_id, package_id=package_id, additional_persons=additional_persons,
    )
    levies = await _evaluation_levies(db, year, insurance_id, package_id, additional_persons)
    return templates.TemplateResponse(request, "insurance/evaluation.html", {
        "request": request, "user": user, "year": year,
        "available_years": await service.available_years(db, year),
        "insurances": await service.get_insurances(db),
        "insurance_id": insurance_id, "package_id": package_id, "additional_persons": additional_persons,
        "rows": rows, "levies": levies,
        "insured_parcels": len({r["contract"].parcel_id for r in rows if r["insured"]}),
        "total_overall": sum((r["total"] for r in rows), Decimal("0")) + sum(p.amount_eur for p in levies),
    })


@router.get("/evaluation/csv")
async def insurance_evaluation_csv(
    request: Request, year: YearQuery = None, insurance_id: str = "", package_id: str = "",
    additional_persons: str = "", db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "insurance", "read")
    year = year or await service.default_year(db)
    rows = await service.get_evaluation(
        db, year, insurance_id=insurance_id, package_id=package_id, additional_persons=additional_persons,
    )

    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    # Issue #364: headers in the club's language, the same labels as the page.
    t = lambda key: t_for(request, f"insurance.evaluation.{key}")
    writer.writerow([
        t("col_parcel"), t("col_insurance"), t("col_package"), t("col_since"), t("col_additional_persons"),
        f'{t("col_cost")} (EUR)',
    ])
    for r in rows:
        contract = r["contract"]
        writer.writerow([
            csv_safe(contract.parcel.plot_number), csv_safe(contract.insurance.name), csv_safe(contract.package.name),
            contract.valid_from.isoformat(), r["additional"], f"{r['total']:.2f}".replace(".", ","),
        ])

    for p in await _evaluation_levies(db, year, insurance_id, package_id, additional_persons):
        writer.writerow([
            t_for(request, "insurance.all_leased_parcels"), csv_safe(p.package.insurance.name), csv_safe(p.package.name),
            "", "", f"{p.amount_eur:.2f}".replace(".", ","),
        ])

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=insurance_{year}.csv"},
    )
