"""
API router: Insurance -- insurances, packages and prices, contracts,
evaluation (ADR 0162).

Business logic shared with app/routers/insurance.py (HTML) lives in
app/services/insurance.py (ADR 0070) -- this router owns bearer-token
authentication, the fine-grained permission check (require_api_permission,
Group-based like the HTML side), Pydantic body parsing, and JSON
response serialization.
"""
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_auth import require_api_permission
from app.database import get_db
from app.i18n import translate
from app.models import Insurance, InsuranceContract, InsurancePackage, Parcel, User
from app.module_flags import require_module
from app.schemas import (
    InsuranceContractChange, InsuranceContractCreate, InsuranceContractOut, InsuranceContractUpdate,
    InsuranceEvaluationOut, InsuranceIn, InsuranceOut, InsurancePackageOut, InsurancePriceIn, InsurancePriceOut,
)
from app.services import insurance as service

router = APIRouter(
    prefix="/api/v1/insurance",
    tags=["API: Insurance"],
    dependencies=[Depends(require_module("insurance"))],
)

Year = Annotated[int, Path(ge=service.MIN_YEAR, le=service.MAX_YEAR)]


def _conflict(error: service.InsuranceError) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=translate(f"insurance.errors.{error.key}", "en", **error.params),
    )


async def _get(db: AsyncSession, model, object_id: str, name: str):
    obj = await db.get(model, object_id)
    if obj is None:
        raise HTTPException(status_code=404, detail=f"{name} not found")
    return obj


async def _get_contract(db: AsyncSession, contract_id: str) -> InsuranceContract:
    contract = await service.get_contract(db, contract_id)
    if contract is None:
        raise HTTPException(status_code=404, detail="Contract not found")
    return contract


# ---------------------------------------------------------------------------
# Insurances
# ---------------------------------------------------------------------------

async def _insurance_out(db: AsyncSession, insurance_id: str) -> Insurance:
    return next(i for i in await service.get_insurances(db) if i.id == insurance_id)


@router.get("/insurances", response_model=List[InsuranceOut], summary="List insurances with packages and prices")
async def insurances_list(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_api_permission("insurance", "read")),
):
    return await service.get_insurances(db)


@router.post(
    "/insurances", response_model=InsuranceOut, status_code=status.HTTP_201_CREATED, summary="Create insurance",
)
async def insurance_create(
    payload: InsuranceIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_api_permission("insurance", "write")),
):
    try:
        insurance = await service.save_insurance(db, None, **payload.model_dump())
    except service.InsuranceError as e:
        raise _conflict(e)
    await db.commit()
    return await _insurance_out(db, insurance.id)


@router.put("/insurances/{insurance_id}", response_model=InsuranceOut, summary="Update insurance")
async def insurance_update(
    insurance_id: str,
    payload: InsuranceIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_api_permission("insurance", "write")),
):
    insurance = await _get(db, Insurance, insurance_id, "Insurance")
    try:
        await service.save_insurance(db, insurance, **payload.model_dump())
    except service.InsuranceError as e:
        raise _conflict(e)
    await db.commit()
    return await _insurance_out(db, insurance_id)


@router.delete(
    "/insurances/{insurance_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete insurance",
    description="409 while it has contracts.",
)
async def insurance_delete(
    insurance_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_api_permission("insurance", "delete")),
):
    await _get(db, Insurance, insurance_id, "Insurance")
    try:
        await service.delete_insurance(db, await _insurance_out(db, insurance_id))
    except service.InsuranceError as e:
        raise _conflict(e)
    await db.commit()


# ---------------------------------------------------------------------------
# Packages and prices
# ---------------------------------------------------------------------------

async def _package_out(db: AsyncSession, package: InsurancePackage) -> InsurancePackage:
    await db.refresh(package, attribute_names=["prices"])
    return package


@router.post(
    "/insurances/{insurance_id}/packages", response_model=InsurancePackageOut,
    status_code=status.HTTP_201_CREATED, summary="Create package",
)
async def package_create(
    insurance_id: str,
    payload: InsuranceIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_api_permission("insurance", "write")),
):
    await _get(db, Insurance, insurance_id, "Insurance")
    try:
        package = await service.save_package(db, None, insurance_id=insurance_id, **payload.model_dump())
    except service.InsuranceError as e:
        raise _conflict(e)
    await db.commit()
    return await _package_out(db, package)


@router.put("/packages/{package_id}", response_model=InsurancePackageOut, summary="Update package")
async def package_update(
    package_id: str,
    payload: InsuranceIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_api_permission("insurance", "write")),
):
    package = await _get(db, InsurancePackage, package_id, "Package")
    try:
        await service.save_package(db, package, **payload.model_dump())
    except service.InsuranceError as e:
        raise _conflict(e)
    await db.commit()
    return await _package_out(db, package)


@router.delete(
    "/packages/{package_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete package",
    description="409 while it has contracts.",
)
async def package_delete(
    package_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_api_permission("insurance", "delete")),
):
    package = await _package_out(db, await _get(db, InsurancePackage, package_id, "Package"))
    try:
        await service.delete_package(db, package)
    except service.InsuranceError as e:
        raise _conflict(e)
    await db.commit()


@router.put(
    "/packages/{package_id}/prices/{year}", response_model=InsurancePriceOut, summary="Set the price from a year on",
    description="Applies until a later year has its own price. For `general_levy`, `amount_eur` is the total, "
                "split evenly across all leased parcels without contracts. 409 if the package has contracts then.",
)
async def price_set(
    package_id: str,
    year: Year,
    payload: InsurancePriceIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_api_permission("insurance", "write")),
):
    await _get(db, InsurancePackage, package_id, "Package")
    try:
        price = await service.save_price(db, package_id, year, **payload.model_dump())
    except service.InsuranceError as e:
        raise _conflict(e)
    await db.commit()
    await db.refresh(price)
    return price


@router.delete(
    "/packages/{package_id}/prices/{year}", status_code=status.HTTP_204_NO_CONTENT, summary="Remove a year's price",
)
async def price_delete(
    package_id: str,
    year: Year,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_api_permission("insurance", "delete")),
):
    package = await _package_out(db, await _get(db, InsurancePackage, package_id, "Package"))
    try:
        await service.delete_price(db, package, year)
    except service.InsuranceError as e:
        raise _conflict(e)
    await db.commit()


# ---------------------------------------------------------------------------
# Contracts
# ---------------------------------------------------------------------------

def _contract_out(contract: InsuranceContract) -> dict:
    return {
        "id": contract.id, "parcel_id": contract.parcel_id, "insurance_id": contract.insurance_id,
        "package_id": contract.package_id, "valid_from": contract.valid_from, "valid_until": contract.valid_until,
        "needs_check": service.needs_check(contract),
        "household_member_ids": [p.member_id for p in contract.persons if not p.is_additional],
        "additional_person_member_ids": [p.member_id for p in contract.persons if p.is_additional],
    }


@router.get("/contracts", response_model=List[InsuranceContractOut], summary="List contracts")
async def contracts_list(
    parcel_id: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_api_permission("insurance", "read")),
):
    return [_contract_out(c) for c in await service.get_contracts(db, parcel_id=parcel_id)]


@router.post(
    "/contracts", response_model=InsuranceContractOut, status_code=status.HTTP_201_CREATED, summary="Create contract",
    description="409 while the parcel already has a contract under the same insurance on that date.",
)
async def contract_create(
    payload: InsuranceContractCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_api_permission("insurance", "write")),
):
    await _get(db, Parcel, payload.parcel_id, "Parcel")
    try:
        contract = await service.create_contract(db, **payload.model_dump())
    except service.InsuranceError as e:
        raise _conflict(e)
    await db.commit()
    return _contract_out(contract)


@router.put(
    "/contracts/{contract_id}", response_model=InsuranceContractOut, summary="Correct a contract",
    description="Edits it in place and replaces the covered persons. Package and start date are fixed once "
                "the contract has been billed.",
)
async def contract_correct(
    contract_id: str,
    payload: InsuranceContractUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_api_permission("insurance", "write")),
):
    contract = await _get_contract(db, contract_id)
    try:
        contract = await service.correct_contract(db, contract, **payload.model_dump())
    except service.InsuranceError as e:
        raise _conflict(e)
    await db.commit()
    return _contract_out(contract)


@router.post(
    "/contracts/{contract_id}/change", response_model=InsuranceContractOut,
    summary="Change the package or end the contract",
    description="Takes effect on 1 January of `from_year`. Returns the contract that applies from then on, "
                "or the ended one if no package is given.",
)
async def contract_change(
    contract_id: str,
    payload: InsuranceContractChange,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_api_permission("insurance", "write")),
):
    contract = await _get_contract(db, contract_id)
    try:
        contract = await service.change_contract(db, contract, **payload.model_dump())
    except service.InsuranceError as e:
        raise _conflict(e)
    await db.commit()
    return _contract_out(contract)


@router.post("/contracts/{contract_id}/reopen", response_model=InsuranceContractOut, summary="Take back an ending")
async def contract_reopen(
    contract_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_api_permission("insurance", "write")),
):
    contract = await _get_contract(db, contract_id)
    try:
        await service.reopen_contract(db, contract)
    except service.InsuranceError as e:
        raise _conflict(e)
    await db.commit()
    return _contract_out(contract)


@router.delete(
    "/contracts/{contract_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a contract entered by mistake",
    description="409 once it has been billed; end it with `change` instead.",
)
async def contract_delete(
    contract_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_api_permission("insurance", "delete")),
):
    contract = await _get_contract(db, contract_id)
    try:
        await service.delete_contract(db, contract)
    except service.InsuranceError as e:
        raise _conflict(e)
    await db.commit()


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------

@router.get(
    "/evaluation/{year}", response_model=List[InsuranceEvaluationOut],
    summary="Annual report: all contracts of a year with costs",
    description="General levies have no contracts, so they aren't listed.",
)
async def evaluation(
    year: Year,
    insurance_id: Optional[str] = Query(None),
    package_id: Optional[str] = Query(None),
    additional_persons: Optional[str] = Query(None, description="'with' or 'without' persons outside the household"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_api_permission("insurance", "read")),
):
    rows = await service.get_evaluation(
        db, year, insurance_id=insurance_id, package_id=package_id, additional_persons=additional_persons,
    )
    return [{
        **_contract_out(r["contract"]), "year": year, "insured": r["insured"],
        "household_count": r["household"], "additional_person_count": r["additional"],
        "base_cost_eur": r["base"], "additional_cost_eur": r["extra"], "total_cost_eur": r["total"],
    } for r in rows]
