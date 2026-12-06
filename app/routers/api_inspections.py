"""
REST API for parcel inspections (issue #469, ADR 0154, docs/module-inspections.md).
Same service as the web side (app/services/inspections.py). The checklist
goes by field key, like the members' and parcels' custom fields.
"""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_auth import require_api_permission
from app.database import get_db
from app.i18n import t_for
from app.models import Inspection, User
from app.module_flags import require_module
from app.schemas import InspectionIn, InspectionOut, InspectionRoundIn, InspectionRoundOut
from app.services import custom_fields as cf
from app.services import inspections as svc
from app.services.errors import ServiceError

MODULE = "inspections"

router = APIRouter(prefix="/api/v1", tags=["API: Inspections"], dependencies=[Depends(require_module(MODULE))])


def _error(request: Request, error: ServiceError) -> HTTPException:
    code = error.http_status if error.http_status in (404, 409) else status.HTTP_422_UNPROCESSABLE_ENTITY
    return HTTPException(status_code=code, detail=t_for(request, error.key, **error.params))


async def _out(db: AsyncSession, inspection: Inspection) -> InspectionOut:
    out = InspectionOut.model_validate(inspection)
    out.checklist = await cf.api_values(db, svc.TARGET, inspection.id)
    return out


async def _get(request: Request, db: AsyncSession, inspection_id: str) -> Inspection:
    try:
        return await svc.get_inspection(db, inspection_id)
    except ServiceError as e:
        raise _error(request, e)


async def _save(request: Request, db: AsyncSession, inspection: Optional[Inspection], data: InspectionIn, user: User):
    try:
        saved = await svc.save_inspection(
            db, inspection, parcel_id=data.parcel_id, inspected_on=data.inspected_on, round_id=data.round_id or "",
            inspectors=data.inspectors or "", member_present=data.member_present, seen_inside=data.seen_inside,
            overall=data.overall or "", notes=data.notes or "", checklist=None, user_id=user.id,
        )
        if data.checklist:
            await cf.api_update(db, svc.TARGET, saved.id, data.checklist, user.id)
        if not data.overall:
            await svc.apply_suggested_overall(db, saved)
    except ServiceError as e:
        await db.rollback()
        raise _error(request, e)
    await db.commit()
    return await _out(db, await svc.get_inspection(db, saved.id))


@router.get("/inspections", response_model=List[InspectionOut], summary="List and filter inspections")
async def api_inspections_list(
    round_id: str = Query(""), parcel_id: str = Query(""),
    date_from: Optional[date] = Query(None), date_to: Optional[date] = Query(None),
    overall: str = Query("", description="RED, YELLOW or GREEN"),
    limit: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db), user: User = Depends(require_api_permission(MODULE, "read")),
):
    query = svc.filtered_query(round_id=round_id, parcel_id=parcel_id, date_from=date_from, date_to=date_to,
                               overall=overall.upper())
    return [await _out(db, i) for i in (await db.scalars(query.limit(limit).offset(offset))).all()]


@router.post("/inspections", response_model=InspectionOut, status_code=201, summary="Record an inspection")
async def api_inspection_create(request: Request, data: InspectionIn, db: AsyncSession = Depends(get_db),
                                user: User = Depends(require_api_permission(MODULE, "write"))):
    return await _save(request, db, None, data, user)


@router.get("/inspections/{inspection_id}", response_model=InspectionOut, summary="One inspection")
async def api_inspection_get(request: Request, inspection_id: str, db: AsyncSession = Depends(get_db),
                             user: User = Depends(require_api_permission(MODULE, "read"))):
    return await _out(db, await _get(request, db, inspection_id))


@router.put("/inspections/{inspection_id}", response_model=InspectionOut,
            summary="Update an inspection (checklist: only the given keys)")
async def api_inspection_update(request: Request, inspection_id: str, data: InspectionIn,
                                db: AsyncSession = Depends(get_db),
                                user: User = Depends(require_api_permission(MODULE, "write"))):
    return await _save(request, db, await _get(request, db, inspection_id), data, user)


@router.delete("/inspections/{inspection_id}", status_code=204, summary="Delete an inspection")
async def api_inspection_delete(request: Request, inspection_id: str, db: AsyncSession = Depends(get_db),
                                user: User = Depends(require_api_permission(MODULE, "delete"))):
    await svc.delete_inspection(db, await _get(request, db, inspection_id))
    await db.commit()


@router.get("/inspection-rounds", response_model=List[InspectionRoundOut], summary="List inspection rounds")
async def api_rounds_list(db: AsyncSession = Depends(get_db),
                          user: User = Depends(require_api_permission(MODULE, "read"))):
    return await svc.list_rounds(db)


@router.post("/inspection-rounds", response_model=InspectionRoundOut, status_code=201, summary="Create a round")
async def api_round_create(request: Request, data: InspectionRoundIn, db: AsyncSession = Depends(get_db),
                           user: User = Depends(require_api_permission(MODULE, "write"))):
    try:
        round_ = await svc.save_round(db, None, name=data.name, planned_on=data.planned_on, notes=data.notes or "")
    except ServiceError as e:
        await db.rollback()
        raise _error(request, e)
    await db.commit()
    return round_


@router.delete("/inspection-rounds/{round_id}", status_code=204, summary="Delete an empty round")
async def api_round_delete(request: Request, round_id: str, db: AsyncSession = Depends(get_db),
                           user: User = Depends(require_api_permission(MODULE, "delete"))):
    try:
        await svc.delete_round(db, await svc.get_round(db, round_id))
    except ServiceError as e:
        await db.rollback()
        raise _error(request, e)
    await db.commit()
