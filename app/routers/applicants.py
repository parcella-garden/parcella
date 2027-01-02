"""
Applicants module web router: people who applied for a free garden
plot. See docs/module-applicants.md.

Gated by the "applicants" module permission (see app/permissions.py):
ADMIN/BOARD always have full access; other roles need a group grant.
Viewing requires "read"; adding an applicant by hand, editing contact
data, status and board note require "write"; deleting an applicant for
good requires "delete" (ADR 0091 -- the GDPR exception to
historization).

The public side -- the application form on the club website -- lives in
app/routers/api_public.py, behind its own module flag.
"""
import urllib.parse
from datetime import date
from typing import List, Optional

from urllib.parse import urlencode

from fastapi import APIRouter, Request, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models import (
    APPLICANT_OPEN_STATUSES, Applicant, ApplicantSource, ApplicantStatus, ChangeHistory, CustomFieldTarget,
)
from app.permissions import require_permission
from app.module_flags import require_module
from app.templating import templates
from app.models import ProcessSubjectKind
from app.routers.processes import subject_processes
from app.routers.signatures import lease_panel, signature_panel
from app.services.parcel_agreements import agreements_for, save_agreement
from app.services.parcel_deposits import calculated_deposit, handover_deposit, save_deposit
from app.services.signatures import takeover_preview as signature_takeover
from app.services import custom_fields as cf
from app.services.errors import ServiceError
from app.services.applicants import (
    contact_template, create_applicant, delete_applicant, fill_contact_template, find_red_flags,
    send_contact_email, update_applicant,
)
from app.services.parcel_handover import hand_over_parcel, plan_handover, terminated_parcels
from app.parcel_cloud_folders import browse_folder_picker
from app.i18n import DEFAULT_LANGUAGE, t_for

router = APIRouter(
    prefix="/applicants",
    tags=["applicants"],
    dependencies=[Depends(require_module("applicants"))],
)

CF_TARGET = CustomFieldTarget.APPLICANT

# ?filter= on the list page. The default is "new" while there are new
# applications, "open" otherwise (issue #254); the dashboard card counts
# exactly the "new" one -- keep the two in sync (ADR 0019).
_FILTERS = {
    "open": APPLICANT_OPEN_STATUSES,
    "new": (ApplicantStatus.NEW,),
    "closed": (ApplicantStatus.CLOSED, ApplicantStatus.REJECTED),
    "all": None,
}


async def _get_or_404(db: AsyncSession, applicant_id: str) -> Applicant:
    result = await db.execute(
        select(Applicant).options(selectinload(Applicant.created_by)).where(Applicant.id == applicant_id)
    )
    applicant = result.scalar_one_or_none()
    if applicant is None:
        raise HTTPException(status_code=404, detail="Applicant not found")
    return applicant


def _form_values(form) -> dict:
    return {field: form.get(field) for field in ("email", "first_name", "last_name", "phone", "message", "board_note", "applied_at")}


# ---------------------------------------------------------------------------
# List
# ---------------------------------------------------------------------------

@router.get("/", response_class=HTMLResponse)
async def applicants_list(
    request: Request, filter: str = "", search: str = "", cf_field: str = "", cf_value: str = "",
    db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, "applicants", "read")
    new_count = await db.scalar(
        select(func.count()).select_from(Applicant).where(Applicant.status == ApplicantStatus.NEW)
    )
    if filter not in _FILTERS:
        filter = "new" if new_count else "open"

    query = select(Applicant).order_by(Applicant.applied_at.desc())
    statuses = _FILTERS[filter]
    if statuses is not None:
        query = query.where(Applicant.status.in_(statuses))
    search = search.strip()
    if search:
        # Every text field, the board note included -- so a FreeScout
        # ticket number noted down there finds the applicant.
        pattern = f"%{search}%"
        query = query.where(or_(
            Applicant.first_name.ilike(pattern), Applicant.last_name.ilike(pattern),
            Applicant.email.ilike(pattern), Applicant.phone.ilike(pattern),
            Applicant.message.ilike(pattern), Applicant.board_note.ilike(pattern),
        ))
    # A field picked without a value yet doesn't filter, it only offers its values.
    cf_active, cf_value = cf.clean_filter(cf_field, cf_value)
    custom = cf.filter_condition(CF_TARGET, Applicant.id, cf_active, cf_value)
    if custom is not None:
        query = query.where(custom)
    applicants = (await db.execute(query)).scalars().all()

    # How often each listed address has applied in total -- a hint for
    # the board that someone applied twice, not a merge (see the module
    # doc's "known gaps").
    emails = {a.email for a in applicants}
    counts = {}
    if emails:
        rows = await db.execute(
            select(Applicant.email, func.count()).where(Applicant.email.in_(emails)).group_by(Applicant.email)
        )
        counts = dict(rows.all())

    return templates.TemplateResponse(request, "applicants/list.html", {
        "request": request, "user": user, "applicants": applicants,
        "filter": filter, "search": search, "application_counts": counts, "new_count": new_count,
        "red_flags": await _red_flags(request, db, applicants),
        "cf_field": cf_field[:36], "cf_value": cf_value, **await cf.filter_context(db, CF_TARGET, cf_field[:36]),
        # What the status buttons keep.
        "list_query": urllib.parse.urlencode({
            k: v for k, v in (("search", search), ("cf_field", cf_active), ("cf_value", cf_value)) if v
        }),
    })


# ---------------------------------------------------------------------------
# Create by hand (registered before /{applicant_id})
# ---------------------------------------------------------------------------

@router.get("/new", response_class=HTMLResponse)
async def applicant_new_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, "applicants", "write")
    return templates.TemplateResponse(request, "applicants/form.html", {
        "request": request, "user": user, "values": {}, "today": date.today(),
        **await cf.form_context(db, CF_TARGET, None),
    })


@router.post("/new")
async def applicant_create(request: Request, db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, "applicants", "write")
    form = await request.form()
    values = _form_values(form)
    try:
        await cf.check_form_values(db, CF_TARGET, form)
        applicant = await create_applicant(
            db, **values, source=ApplicantSource.MANUAL, created_by_id=user.id,
        )
    except ServiceError as e:
        return templates.TemplateResponse(request, "applicants/form.html", {
            "request": request, "user": user, "values": values, "today": date.today(),
            "error": e.key, "error_params": e.params, **await cf.form_context(db, CF_TARGET, None, form),
        }, status_code=e.http_status)
    await cf.save_form_values(db, CF_TARGET, applicant.id, form, user.id)
    await db.commit()
    return RedirectResponse(url=f"/applicants/{applicant.id}", status_code=303)


# ---------------------------------------------------------------------------
# Detail / edit / delete
# ---------------------------------------------------------------------------

async def _red_flags(request: Request, db: AsyncSession, applicants) -> dict:
    """Matches against red-flagged external contacts (ADR 0098) -- none
    while the external contacts module is switched off."""
    if not getattr(request.state, "module_flags", {}).get("external_contacts", True):
        return {}
    return await find_red_flags(db, applicants)


async def _detail_context(request, db, user, applicant, error=None, contact_body=None, error_params=None, form=None) -> dict:
    """`form`: a refused submission, shown again as typed."""
    others = (await db.execute(
        select(Applicant)
        .where(Applicant.email == applicant.email, Applicant.id != applicant.id)
        .order_by(Applicant.applied_at.desc())
    )).scalars().all()
    history = (await db.execute(
        select(ChangeHistory)
        .options(selectinload(ChangeHistory.changed_by))
        .where(ChangeHistory.entity_type == "Applicant", ChangeHistory.entity_id == applicant.id)
        .order_by(ChangeHistory.changed_at.desc())
    )).scalars().all()
    return {
        "request": request, "user": user, "applicant": applicant,
        "other_applications": others, "history": history,
        "statuses": list(ApplicantStatus), "error": error, "error_params": error_params, "today": date.today(),
        "typed": {**_form_values(form), "status": form.get("status")} if form else None,
        **await cf.form_context(db, CF_TARGET, applicant.id, form),
        "custom_field_names": await cf.history_fields(db, CF_TARGET),
        "is_open": applicant.status in APPLICANT_OPEN_STATUSES,
        "red_flags": (await _red_flags(request, db, [applicant])).get(applicant.id, []),
        # Issue #267: the "Contact applicant" box, only on a NEW application.
        "contact_body": contact_body if contact_body is not None else (
            await fill_contact_template(db, await contact_template(db, _lang(request)), applicant)
            if applicant.status == ApplicantStatus.NEW else ""
        ),
        "contacted": request.query_params.get("contacted") == "1",
        "subject_processes": await subject_processes(request, db, ProcessSubjectKind.APPLICANT, applicant.id),
        "signatures": await signature_panel(request, db, user, applicant=applicant),
    }


def _lang(request: Request) -> str:
    return getattr(request.state, "language", DEFAULT_LANGUAGE)


@router.get("/{applicant_id}", response_class=HTMLResponse)
async def applicant_detail(applicant_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, "applicants", "read")
    applicant = await _get_or_404(db, applicant_id)
    return templates.TemplateResponse(
        request, "applicants/detail.html", await _detail_context(request, db, user, applicant),
    )


@router.post("/{applicant_id}/edit")
async def applicant_update(applicant_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, "applicants", "write")
    applicant = await _get_or_404(db, applicant_id)
    form = await request.form()
    changes = _form_values(form)
    if form.get("status") in ApplicantStatus.__members__:
        changes["status"] = form.get("status")
    try:
        await cf.save_form_values(db, CF_TARGET, applicant_id, form, user.id)  # committed with the rest
        await update_applicant(db, applicant, changed_by_id=user.id, **changes)
    except ServiceError as e:
        await db.rollback()
        applicant = await _get_or_404(db, applicant_id)
        return templates.TemplateResponse(
            request, "applicants/detail.html",
            await _detail_context(request, db, user, applicant, error=e.key, error_params=e.params, form=form),
            status_code=e.http_status,
        )
    return RedirectResponse(url=f"/applicants/{applicant_id}", status_code=303)


@router.post("/{applicant_id}/contact")
async def applicant_contact(applicant_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    """Issue #267: email the (edited) boilerplate to a NEW applicant,
    then set the status to CONTACTED."""
    user = await require_permission(request, db, "applicants", "write")
    applicant = await _get_or_404(db, applicant_id)
    body = (await request.form()).get("body") or ""
    try:
        await send_contact_email(db, applicant, body=body, lang=_lang(request), changed_by_id=user.id)
    except ServiceError as e:
        # send_contact_email() raises before it changes anything -- no
        # rollback (it would also expire `user`, which the page needs).
        return templates.TemplateResponse(
            request, "applicants/detail.html",
            await _detail_context(request, db, user, applicant, error=e.key, contact_body=body),
            status_code=e.http_status,
        )
    return RedirectResponse(url=f"/applicants/{applicant_id}?contacted=1", status_code=303)


@router.post("/{applicant_id}/delete")
async def applicant_delete(applicant_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, "applicants", "delete")
    applicant = await _get_or_404(db, applicant_id)
    await delete_applicant(db, applicant)
    return RedirectResponse(url="/applicants/", status_code=303)


# ---------------------------------------------------------------------------
# Handing a terminated parcel over (ADR 0101)
# ---------------------------------------------------------------------------

def _parse_handover_date(value: Optional[str]) -> date:
    try:
        return date.fromisoformat(value) if value else date.today()
    except ValueError:
        return date.today()


async def _handover_permission(request: Request, db: AsyncSession):
    """Touches applicants and members/parcels alike -- needs write on both."""
    user = await require_permission(request, db, "applicants", "write")
    await require_permission(request, db, "members_parcels", "write")
    return user


def _can_manage_folders(request: Request) -> bool:
    """Parcel cloud folders are full-access only (docs/module-cloud-storage.md);
    the old folder is retired on a handover regardless."""
    return bool(getattr(request.state, "module_flags", {}).get("cloud_storage")) and getattr(
        request.state, "is_full_access", False,
    )


async def _handover_context(
    request: Request, db: AsyncSession, user, applicant: Applicant, *,
    parcel_id: str, handover_date: date, co_applicant_ids: list[str],
    new_folder_path: str = "", pick_path: Optional[str] = None, error=None,
) -> dict:
    can_manage_folders = _can_manage_folders(request)
    result = await db.execute(
        select(Applicant)
        .where(Applicant.id != applicant.id, Applicant.status.in_(APPLICANT_OPEN_STATUSES))
        .order_by(Applicant.last_name, Applicant.first_name, Applicant.applied_at)
    )
    plan = None
    if parcel_id and error is None:
        try:
            plan = await plan_handover(
                db, parcel_id=parcel_id, applicant_ids=[applicant.id, *co_applicant_ids],
                handover_date=handover_date, new_folder_path=new_folder_path if can_manage_folders else None,
            )
        except ServiceError as e:
            error = e
    picker = None
    if can_manage_folders and pick_path is not None:
        picker = await browse_folder_picker(
            db, pick_path,
            root_label=t_for(request, "parcels.detail.cloud_picker_root_label"),
            not_configured_message=t_for(request, "parcels.detail.cloud_not_configured"),
        )
    return {
        "request": request, "user": user, "applicant": applicant,
        "parcels": await terminated_parcels(db), "co_applicant_candidates": result.scalars().all(),
        "parcel_id": parcel_id, "handover_date": handover_date, "co_applicant_ids": co_applicant_ids,
        "can_manage_folders": can_manage_folders, "new_folder_path": new_folder_path, "picker": picker,
        "plan": plan, "error": error,
        "term_error": key if (key := request.query_params.get("term_error") or "").startswith(
            ("parcels.agreements.errors.", "parcels.deposit.errors.")) else "",
        # The lease for this handover (issue #282 part 3): sent before the
        # handover to the applicant + co-applicants and the board.
        "lease": await lease_panel(request, db, parcel_id, plan.handover_date) if plan else None,
        # ADR 0164: those starting on the handover date or later are the new leaseholders'.
        "open_agreements": [a for a in await agreements_for(db, [parcel_id]) if not a.is_former] if plan else [],
        "calculated_deposit": await calculated_deposit(db, parcel_id) if plan else None,
        "new_deposit": await handover_deposit(db, parcel_id, plan.handover_date) if plan else None,
        # Values from signed documents that go into the new members (ADR 0149).
        "takeover": {
            t.applicant.id: await signature_takeover(db, t.applicant.id) for t in (plan.incoming if plan else [])
        } if getattr(request.state, "module_flags", {}).get("signatures") else {},
    }


@router.get("/{applicant_id}/assign-parcel", response_class=HTMLResponse)
async def applicant_assign_parcel_page(
    applicant_id: str, request: Request,
    parcel_id: str = "", handover_date: str = "", co_applicant_ids: List[str] = Query([]),
    new_folder_path: str = "", cloud_pick: str = "", pick_path: str = "",
    db: AsyncSession = Depends(get_db),
):
    user = await _handover_permission(request, db)
    applicant = await _get_or_404(db, applicant_id)
    return templates.TemplateResponse(
        request, "applicants/assign_parcel.html",
        await _handover_context(
            request, db, user, applicant, parcel_id=parcel_id,
            handover_date=_parse_handover_date(handover_date), co_applicant_ids=co_applicant_ids,
            new_folder_path=new_folder_path, pick_path=pick_path if cloud_pick == "1" else None,
        ),
    )


@router.post("/{applicant_id}/assign-parcel")
async def applicant_assign_parcel(applicant_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    user = await _handover_permission(request, db)
    applicant = await _get_or_404(db, applicant_id)
    form = await request.form()
    parcel_id = form.get("parcel_id") or ""
    handover_date = _parse_handover_date(form.get("handover_date"))
    co_applicant_ids = form.getlist("co_applicant_ids")
    new_folder_path = (form.get("new_folder_path") or "") if _can_manage_folders(request) else ""
    try:
        plan = await plan_handover(
            db, parcel_id=parcel_id, applicant_ids=[applicant.id, *co_applicant_ids],
            handover_date=handover_date, new_folder_path=new_folder_path,
        )
    except ServiceError as e:
        # plan_handover() validates before anything is changed -- no rollback needed.
        return templates.TemplateResponse(
            request, "applicants/assign_parcel.html",
            await _handover_context(
                request, db, user, applicant, parcel_id=parcel_id, handover_date=handover_date,
                co_applicant_ids=co_applicant_ids, new_folder_path=new_folder_path, error=e,
            ),
            status_code=e.http_status,
        )
    await hand_over_parcel(db, plan, acting_user=user)
    return RedirectResponse(url=f"/parcels/{parcel_id}", status_code=303)


async def _save_for_new_leaseholders(applicant_id: str, request: Request, db: AsyncSession, anchor: str) -> RedirectResponse:
    """From the preview: something agreed with the new leaseholders, kept on
    the parcel from the handover date on (ADR 0164, 0165)."""
    user = await _handover_permission(request, db)
    await _get_or_404(db, applicant_id)
    form = await request.form()
    parcel_id = str(form.get("parcel_id") or "")
    handover_date = _parse_handover_date(form.get("handover_date"))
    co_applicant_ids = [str(i) for i in form.getlist("co_applicant_ids")]
    query = [("parcel_id", parcel_id), ("handover_date", handover_date.isoformat()),
             ("new_folder_path", str(form.get("new_folder_path") or "")), *(("co_applicant_ids", i) for i in co_applicant_ids)]
    try:
        await plan_handover(db, parcel_id=parcel_id, applicant_ids=[applicant_id, *co_applicant_ids],
                            handover_date=handover_date)
        if anchor == "deposit":
            await save_deposit(db, parcel_id, amount=form.get("amount"), valid_from=handover_date, user_id=user.id,
                               deposit=await handover_deposit(db, parcel_id, handover_date), handover=True)
        else:
            await save_agreement(db, parcel_id, text=str(form.get("text") or ""), valid_from=handover_date, user_id=user.id)
        await db.commit()
    except ServiceError as e:
        await db.rollback()
        query.append(("term_error", e.key))
    return RedirectResponse(f"/applicants/{applicant_id}/assign-parcel?{urlencode(query)}#{anchor}", status_code=303)


@router.post("/{applicant_id}/assign-parcel/agreement")
async def applicant_assign_parcel_agreement(applicant_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    return await _save_for_new_leaseholders(applicant_id, request, db, "agreements")


@router.post("/{applicant_id}/assign-parcel/deposit", dependencies=[Depends(require_module("deposits"))])
async def applicant_assign_parcel_deposit(applicant_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    return await _save_for_new_leaseholders(applicant_id, request, db, "deposit")
