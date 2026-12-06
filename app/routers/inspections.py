"""
Parcel inspections, web side (issue #469, ADR 0154, docs/module-inspections.md).
Business logic lives in app/services/inspections.py, shared with the API.
The /rounds and /new routes are declared before /{inspection_id}.
"""
from datetime import date
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.i18n import t_for
from app.models import Inspection, Parcel, ParcelStatus, User
from app.module_flags import require_module
from app.permissions import has_permission, require_permission
from app.services import custom_fields as cf
from app.services import inspections as svc
from app.services.errors import ServiceError
from app.templating import templates

MODULE = "inspections"

router = APIRouter(
    prefix="/inspections",
    tags=["inspections"],
    dependencies=[Depends(require_module(MODULE))],
)


def _message(request: Request, error: ServiceError) -> str:
    if error.http_status in (403, 404):
        raise HTTPException(status_code=error.http_status, detail=t_for(request, error.key))
    return t_for(request, error.key, **error.params)


def _redirect(url: str, error: str = "") -> RedirectResponse:
    return RedirectResponse(url + (f"?error={quote(error[:300])}" if error else ""), status_code=303)


def _date_or_none(text: str) -> Optional[date]:
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


async def _get_or_404(request: Request, db: AsyncSession, inspection_id: str) -> Inspection:
    try:
        return await svc.get_inspection(db, inspection_id)
    except ServiceError as e:
        _message(request, e)


# ---------------------------------------------------------------------------
# List
# ---------------------------------------------------------------------------

@router.get("/", response_class=HTMLResponse)
async def inspections_list(
    request: Request, round_id: str = "", parcel_id: str = "", date_from: str = "", date_to: str = "",
    overall: str = "", cf_field: str = "", cf_value: str = "", db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, MODULE, "read")
    query = svc.filtered_query(
        round_id=round_id[:36], parcel_id=parcel_id[:36], date_from=_date_or_none(date_from),
        date_to=_date_or_none(date_to), overall=overall, cf_field=cf_field, cf_value=cf_value,
    )
    inspections = (await db.scalars(query.limit(1000))).all()
    rating_fields = [f for f in await cf.list_fields(db, svc.TARGET) if f.kind.name == "RATING"]
    return templates.TemplateResponse(request, "inspections/list.html", {
        "request": request, "user": user, "inspections": inspections, "rating_fields": rating_fields,
        "values": await cf.csv_values(db, svc.TARGET, [i.id for i in inspections]),
        "rounds": await svc.list_rounds(db), "parcels": await _parcels(db),
        "f": {"round_id": round_id, "parcel_id": parcel_id, "date_from": date_from, "date_to": date_to,
              "overall": overall, "cf_field": cf_field, "cf_value": cf_value},
        **await cf.filter_context(db, svc.TARGET, cf_field[:36]),
        "can_write": has_permission(request.state.permissions, MODULE, "write"),
    })


async def _parcels(db: AsyncSession):
    return (await db.scalars(
        select(Parcel).where(Parcel.status != ParcelStatus.DELETED).order_by(Parcel.plot_number)
    )).all()


# ---------------------------------------------------------------------------
# Rounds
# ---------------------------------------------------------------------------

@router.get("/rounds", response_class=HTMLResponse)
async def rounds_list(request: Request, error: str = "", db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, MODULE, "read")
    rounds = await svc.list_rounds(db)
    counts = dict((await db.execute(
        select(Inspection.round_id, func.count()).where(Inspection.round_id.is_not(None)).group_by(Inspection.round_id)
    )).all())
    return templates.TemplateResponse(request, "inspections/rounds.html", {
        "request": request, "user": user, "rounds": rounds, "counts": counts, "error": error[:300],
        "can_write": has_permission(request.state.permissions, MODULE, "write"),
    })


@router.post("/rounds")
async def round_create(request: Request, db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, MODULE, "write")
    form = await request.form()
    try:
        round_ = await svc.save_round(db, None, name=form.get("name", ""), planned_on=form.get("planned_on", ""),
                                      notes=form.get("notes", ""))
    except ServiceError as e:
        await db.rollback()
        return _redirect("/inspections/rounds", _message(request, e))
    await db.commit()
    return _redirect(f"/inspections/rounds/{round_.id}")


async def _round_or_404(request: Request, db: AsyncSession, round_id: str):
    try:
        return await svc.get_round(db, round_id)
    except ServiceError as e:
        _message(request, e)


@router.get("/rounds/{round_id}", response_class=HTMLResponse)
async def round_detail(request: Request, round_id: str, error: str = "", db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, MODULE, "read")
    round_ = await _round_or_404(request, db, round_id)
    return templates.TemplateResponse(request, "inspections/round.html", {
        "request": request, "user": user, "round": round_, "progress": await svc.round_progress(db, round_),
        "error": error[:300],
        "can_write": has_permission(request.state.permissions, MODULE, "write"),
        "can_delete": has_permission(request.state.permissions, MODULE, "delete"),
    })


@router.post("/rounds/{round_id}/edit")
async def round_edit(request: Request, round_id: str, db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, MODULE, "write")
    round_ = await _round_or_404(request, db, round_id)
    form = await request.form()
    try:
        await svc.save_round(db, round_, name=form.get("name", ""), planned_on=form.get("planned_on", ""),
                             notes=form.get("notes", ""))
    except ServiceError as e:
        await db.rollback()
        return _redirect(f"/inspections/rounds/{round_id}", _message(request, e))
    await db.commit()
    return _redirect(f"/inspections/rounds/{round_id}")


@router.post("/rounds/{round_id}/close")
async def round_close(request: Request, round_id: str, db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, MODULE, "write")
    round_ = await _round_or_404(request, db, round_id)
    form = await request.form()
    await svc.set_round_closed(db, round_, form.get("closed") == "1")
    await db.commit()
    return _redirect(f"/inspections/rounds/{round_id}")


@router.post("/rounds/{round_id}/delete")
async def round_delete(request: Request, round_id: str, db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, MODULE, "delete")
    round_ = await _round_or_404(request, db, round_id)
    try:
        await svc.delete_round(db, round_)
    except ServiceError as e:
        await db.rollback()
        return _redirect(f"/inspections/rounds/{round_id}", _message(request, e))
    await db.commit()
    return _redirect("/inspections/rounds")


# ---------------------------------------------------------------------------
# Create / edit
# ---------------------------------------------------------------------------

def _tristate_text(value: Optional[bool]) -> str:
    return {True: "yes", False: "no"}.get(value, "")


async def _form_page(request: Request, db: AsyncSession, user, inspection: Optional[Inspection], values: dict,
                     checklist: Optional[dict] = None, error: str = "", status_code: int = 200):
    ctx = await cf.form_context(db, svc.TARGET, inspection.id if inspection else None)
    if checklist is not None:
        ctx["custom_values"] = {f.id: checklist.get(f.id) or "" for f in ctx["custom_fields"]}
    rounds = [r for r in await svc.list_rounds(db) if not r.closed_at or r.id == values.get("round_id")]
    return templates.TemplateResponse(request, "inspections/form.html", {
        "request": request, "user": user, "inspection": inspection, "v": values, "error": error,
        "rounds": rounds, "parcels": await _parcels(db), **ctx,
    }, status_code=status_code)


def _form_values(form) -> dict:
    return {k: (form.get(k) or "") for k in (
        "parcel_id", "round_id", "inspected_on", "inspectors", "member_present", "seen_inside", "overall", "notes",
    )}


def _checklist(form) -> Optional[dict]:
    if form.get(cf.FORM_MARKER) != "1":
        return None
    return {k[len(cf.FORM_PREFIX):]: v for k, v in form.items() if k.startswith(cf.FORM_PREFIX)}


async def _save(request: Request, db: AsyncSession, user, inspection: Optional[Inspection]):
    form = await request.form()
    values, checklist = _form_values(form), _checklist(form)
    user_id, inspection_id = user.id, inspection.id if inspection else None
    try:
        saved = await svc.save_inspection(
            db, inspection, parcel_id=values["parcel_id"], round_id=values["round_id"],
            inspected_on=values["inspected_on"], inspectors=values["inspectors"],
            member_present=svc.parse_tristate(values["member_present"]),
            seen_inside=svc.parse_tristate(values["seen_inside"]), overall=values["overall"],
            notes=values["notes"], checklist=checklist, user_id=user.id,
        )
    except ServiceError as e:
        await db.rollback()  # expires everything loaded so far: reload what the page shows
        user = await db.get(User, user_id)
        inspection = await svc.get_inspection(db, inspection_id) if inspection_id else None
        return await _form_page(request, db, user, inspection, values, checklist, _message(request, e), 400)
    await db.commit()
    return _redirect(f"/inspections/{saved.id}")


@router.get("/new", response_class=HTMLResponse)
async def inspection_new_page(request: Request, round_id: str = "", parcel_id: str = "",
                              db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, MODULE, "write")
    return await _form_page(request, db, user, None, {
        "round_id": round_id[:36], "parcel_id": parcel_id[:36], "inspected_on": date.today().isoformat(),
        "inspectors": user.name,
    })


@router.post("/new")
async def inspection_create(request: Request, db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, MODULE, "write")
    return await _save(request, db, user, None)


@router.get("/{inspection_id}", response_class=HTMLResponse)
async def inspection_detail(request: Request, inspection_id: str, db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, MODULE, "read")
    inspection = await _get_or_404(request, db, inspection_id)
    previous = await svc.previous_inspection(db, inspection)
    return templates.TemplateResponse(request, "inspections/detail.html", {
        "request": request, "user": user, "inspection": inspection, "previous": previous,
        "rows": await svc.comparison(db, inspection, previous),
        "can_write": has_permission(request.state.permissions, MODULE, "write"),
        "can_delete": has_permission(request.state.permissions, MODULE, "delete"),
    })


@router.get("/{inspection_id}/edit", response_class=HTMLResponse)
async def inspection_edit_page(request: Request, inspection_id: str, db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, MODULE, "write")
    inspection = await _get_or_404(request, db, inspection_id)
    return await _form_page(request, db, user, inspection, {
        "parcel_id": inspection.parcel_id, "round_id": inspection.round_id or "",
        "inspected_on": inspection.inspected_on.isoformat(), "inspectors": inspection.inspectors or "",
        "member_present": _tristate_text(inspection.member_present),
        "seen_inside": _tristate_text(inspection.seen_inside),
        "overall": inspection.overall.value if inspection.overall else "", "notes": inspection.notes or "",
    })


@router.post("/{inspection_id}/edit")
async def inspection_edit(request: Request, inspection_id: str, db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, MODULE, "write")
    return await _save(request, db, user, await _get_or_404(request, db, inspection_id))


@router.post("/{inspection_id}/delete")
async def inspection_delete(request: Request, inspection_id: str, db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, MODULE, "delete")
    inspection = await _get_or_404(request, db, inspection_id)
    round_id = inspection.round_id
    await svc.delete_inspection(db, inspection)
    await db.commit()
    return _redirect(f"/inspections/rounds/{round_id}" if round_id else "/inspections/")
