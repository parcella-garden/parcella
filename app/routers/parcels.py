"""
Parcels router: list, create, edit, assignments, CSV import/export.
"""
import base64
import csv
import io
from datetime import date, datetime, timezone
from typing import List, Optional
from urllib.parse import quote as urlquote, urlencode

from fastapi import APIRouter, Request, Form, Depends, UploadFile, File, HTTPException, Query
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select, or_
from sqlalchemy.orm import selectinload

from app.database import get_db, active_member_filter
from app.csv_utils import (
    csv_safe,
    decode_csv_upload,
    sniff_csv_delimiter,
    guess_column_mapping,
    parse_column_mapping,
    parse_mapped_csv_rows,
)
from app.models import (
    Parcel, ParcelStatus, MemberParcel, Member, ChangeHistory
)
from app.auth import require_admin
from app.permissions import has_permission, require_permission
from app.member_filters import clean_member_ids
from app.i18n import t_for
from app.module_flags import require_module
from app.cloud_storage import get_cloud_storage_provider, CloudStorageError
from app.parcel_cloud_folders import (
    get_active_folder, set_active_folder, deactivate_if_vacant, InvalidCloudPathError,
    sanitize_browse_subpath, browse_folder_picker, get_scheduled_folder,
)
from app.models import ProcessSubjectKind
from app.routers.processes import subject_processes
from app.services.errors import ServiceError
from app.services import custom_fields as cf
from app.services.inspections import latest_for_parcel as latest_inspection
from app.models import CustomFieldTarget
from app.paging import page_of, paginate, with_page
from app.services.external_contacts import contact_person_links
from app.services.parcel_agreements import agreements_for, get_agreement, save_agreement
from app.services.finances import active_accounts
from app.services.parcel_deposits import calculated_deposit, deposit_states, get_deposit, save_deposit, tenancy_start
from app.services.parcels import (
    filtered_parcels_query,
    create_parcel, update_parcel, assign_member, update_assignment,
    end_assignment, delete_assignment_history,
)

router = APIRouter(prefix="/parcels", tags=["parcels"])
from app.routers.signatures import lease_panel
from app.templating import templates


async def _get_parcel_with_details(db: AsyncSession, parcel_id: str) -> Optional[Parcel]:
    result = await db.execute(
        select(Parcel)
        .options(
            selectinload(Parcel.member_assignments).selectinload(MemberParcel.member)
        )
        .where(Parcel.id == parcel_id)
    )
    return result.scalar_one_or_none()


def _parcels_list_query_string(search: str, status_filter: str, cf_field: str = "", cf_value: str = "") -> str:
    """The current /parcels/ list filter as a query string (no leading
    '?', empty if nothing is set). Issue #202: carried from each list
    row onto its detail page, and back out again via the detail page's
    Previous/Next buttons, so paging through a filtered view (e.g. only
    terminated parcels) doesn't silently fall back to the full list."""
    params = {}
    if search:
        params["search"] = search
    if status_filter:
        params["status_filter"] = status_filter
    if cf_field and cf_value:
        params["cf_field"], params["cf_value"] = cf_field, cf_value
    return urlencode(params)


@router.get("/", response_class=HTMLResponse)
async def parcels_list(
    request: Request,
    search: str = "",
    status_filter: str = "",
    cf_field: str = "",
    cf_value: str = "",
    page: int = Query(1, ge=1),
    db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, "members_parcels", "read")

    query = filtered_parcels_query(search, status_filter, cf_field, cf_value).options(
        selectinload(Parcel.member_assignments).selectinload(MemberParcel.member)
    )
    parcels_page = await paginate(db, query, page)
    parcels = parcels_page.items
    # The footer's area covers the whole filter, not just this page.
    filtered = filtered_parcels_query(search, status_filter, cf_field, cf_value).subquery()
    total_area = await db.scalar(select(func.coalesce(func.sum(filtered.c.area_sqm), 0)))

    return templates.TemplateResponse(
        request, "parcels/list.html",
        {
            "request": request,
            "user": user,
            "parcels": parcels,
            "page": parcels_page,
            "total_area": total_area,
            "search": search,
            "status_filter": status_filter,
            "ParcelStatus": ParcelStatus,
            "list_query_string": _parcels_list_query_string(search, status_filter, cf_field, cf_value),
            "cf_field": cf_field, "cf_value": cf_value,
            **await cf.filter_context(db, CustomFieldTarget.PARCEL, cf_field),
        },
    )


@router.get("/new", response_class=HTMLResponse)
async def parcel_new_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, "members_parcels", "write")
    return templates.TemplateResponse(
        request, "parcels/form.html",
        {"request": request, "user": user, "parcel": None, **await cf.form_context(db, CustomFieldTarget.PARCEL, None)},
    )


@router.post("/new")
async def parcel_create(
    request: Request,
    plot_number: str = Form(...),
    area_sqm: str = Form(""),
    latitude: str = Form(""),
    longitude: str = Form(""),
    notes: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, "members_parcels", "write")

    area = None
    if area_sqm.strip():
        try:
            area = float(area_sqm.replace(",", "."))
        except ValueError:
            pass

    lat = None
    if latitude.strip():
        try:
            lat = float(latitude.replace(",", "."))
        except ValueError:
            pass

    lng = None
    if longitude.strip():
        try:
            lng = float(longitude.replace(",", "."))
        except ValueError:
            pass

    # Loaded before anything is written: the error path renders the
    # form straight from this session.
    custom_ctx = await cf.form_context(db, CustomFieldTarget.PARCEL, None)
    try:
        parcel = await create_parcel(
            db, plot_number=plot_number, area_sqm=area, latitude=lat, longitude=lng, notes=notes,
        )
        await cf.save_form_values(db, CustomFieldTarget.PARCEL, parcel.id, await request.form(), user.id)
    except ServiceError as e:
        return templates.TemplateResponse(
            request, "parcels/form.html",
            {"request": request, "user": user, "parcel": None, "error": t_for(request, e.key, **e.params), **custom_ctx},
            status_code=e.http_status,
        )

    await db.commit()
    return RedirectResponse(f"/parcels/{parcel.id}", status_code=302)


@router.get("/{parcel_id}", response_class=HTMLResponse)
async def parcel_detail(
    parcel_id: str,
    request: Request,
    cloud_path: str = "",
    cloud_pick: str = "",
    pick_path: str = "",
    search: str = "",
    status_filter: str = "",
    cf_field: str = "",
    cf_value: str = "",
    db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, "members_parcels", "read")
    parcel = await _get_parcel_with_details(db, parcel_id)

    if not parcel:
        raise HTTPException(status_code=404, detail=t_for(request, "parcels.errors.parcel_not_found"))

    # Previous/Next buttons (issue #202): see the identical comment in
    # app/routers/members.py's member_detail for the reasoning.
    ordered_ids = (
        await db.scalars(filtered_parcels_query(search, status_filter, cf_field, cf_value).with_only_columns(Parcel.id))
    ).all()
    prev_parcel_id = None
    next_parcel_id = None
    list_page = 1
    if parcel_id in ordered_ids:
        idx = ordered_ids.index(parcel_id)
        list_page = page_of(idx)
        if idx > 0:
            prev_parcel_id = ordered_ids[idx - 1]
        if idx < len(ordered_ids) - 1:
            next_parcel_id = ordered_ids[idx + 1]
    list_query_string = _parcels_list_query_string(search, status_filter, cf_field, cf_value)

    # All members, for assignment
    members_result = await db.execute(
        select(Member)
        .where(active_member_filter())
        .order_by(Member.last_name, Member.first_name)
    )
    all_members = members_result.scalars().all()
    # Compact list for the searchable select field in the template
    # (JSON-serializable, instead of juggling map/zip in Jinja)
    all_members_json = [{"id": m.id, "name": m.full_name} for m in all_members]

    # Change history of field values
    changes_result = await db.execute(
        select(ChangeHistory)
        .options(selectinload(ChangeHistory.changed_by))
        .where(
            ChangeHistory.entity_type == "Parcel",
            ChangeHistory.entity_id == parcel_id,
        )
        .order_by(ChangeHistory.changed_at.desc())
    )
    changes = changes_result.scalars().all()

    module_flags = getattr(request.state, "module_flags", {})
    # The tenants' contact persons (ADR 0161) are external contacts: their permission applies.
    tenant_contacts = []
    if module_flags.get("external_contacts") and has_permission(request.state.permissions, "external_contacts", "read"):
        tenant_contacts = await contact_person_links(
            db, member_ids=[a.member_id for a in parcel.member_assignments if not a.is_former],
        )
    cloud_storage_enabled = bool(module_flags.get("cloud_storage")) and getattr(request.state, "is_full_access", False)
    cloud_folder = None
    cloud_files = None
    cloud_error = None
    # Issue #201: cloud_path is the subpath, relative to the parcel's
    # configured folder root, the board member has browsed into -- "" is
    # that root itself. Threaded through folder links, the download
    # route, and the upload form so browsing into a subfolder actually
    # works instead of always just re-listing the root.
    cloud_browse_path = sanitize_browse_subpath(cloud_path)
    cloud_breadcrumbs = []
    # Folder picker: browsing the Nextcloud account tree from its root to
    # pick the parcel's *initial* relative_path, kept fully separate from
    # cloud_path/cloud_files above (which browse *within* an already-saved
    # folder) -- see docs/module-cloud-storage.md.
    picker = {"path": sanitize_browse_subpath(pick_path), "breadcrumbs": [], "entries": None, "error": None}
    picking = cloud_pick == "1"
    cloud_scheduled_folder = None
    if cloud_storage_enabled:
        cloud_folder = await get_active_folder(db, parcel_id)
        cloud_scheduled_folder = await get_scheduled_folder(db, parcel_id)
        if picking:
            picker = await browse_folder_picker(
                db, pick_path,
                root_label=t_for(request, "parcels.detail.cloud_picker_root_label"),
                not_configured_message=t_for(request, "parcels.detail.cloud_not_configured"),
            )
        provider = None if picking else await get_cloud_storage_provider(db)
        try:
            if cloud_folder and not picking:
                cloud_breadcrumbs = [{"name": cloud_folder.relative_path.rsplit("/", 1)[-1], "cloud_path": ""}]
                accumulated = []
                for segment in cloud_browse_path.split("/") if cloud_browse_path else []:
                    accumulated.append(segment)
                    cloud_breadcrumbs.append({"name": segment, "cloud_path": "/".join(accumulated)})

                full_path = cloud_folder.relative_path
                if cloud_browse_path:
                    full_path = f"{full_path}/{cloud_browse_path}"

                if provider is None:
                    cloud_error = t_for(request, "parcels.detail.cloud_not_configured")
                else:
                    try:
                        cloud_files = await provider.list_files(full_path)
                    except CloudStorageError as e:
                        cloud_error = str(e)
        finally:
            if provider is not None:
                await provider.aclose()

    return templates.TemplateResponse(
        request, "parcels/detail.html",
        {
            # One lease for all leaseholders + the board (issue #282 part 3).
            "lease": await lease_panel(request, db, parcel.id),
            "agreements": await agreements_for(db, [parcel.id]),
            "agreement_error": error if (error := request.query_params.get("agreement_error") or "").startswith(
                "parcels.agreements.errors.") else None,
            "deposits": await deposit_states(db, parcel_id=parcel.id),
            "deposit_accounts": await active_accounts(db) if request.state.module_flags["finances"] else [],
            "calculated_deposit": await calculated_deposit(db, parcel.id),
            "tenancy_start": await tenancy_start(db, parcel.id),
            "deposit_error": error if (error := request.query_params.get("deposit_error") or "").startswith(
                "parcels.deposit.errors.") else None,
            "today": date.today(),
            "request": request,
            "user": user,
            "parcel": parcel,
            "all_members": all_members,
            "all_members_json": all_members_json,
            "changes": changes,
            "tenant_contacts": tenant_contacts,
            "custom_field_rows": await cf.view_rows(db, CustomFieldTarget.PARCEL, parcel.id),
            "custom_field_names": await cf.history_fields(db, CustomFieldTarget.PARCEL),
            "last_inspection": await latest_inspection(db, parcel.id) if request.state.module_flags.get("inspections")
            and has_permission(request.state.permissions, "inspections", "read") else None,
            "ParcelStatus": ParcelStatus,
            "cloud_storage_enabled": cloud_storage_enabled,
            "cloud_folder": cloud_folder,
            "cloud_files": cloud_files,
            "cloud_error": cloud_error,
            "cloud_browse_path": cloud_browse_path,
            "cloud_breadcrumbs": cloud_breadcrumbs,
            "cloud_picking": picking,
            "cloud_picker_path": picker["path"],
            "cloud_picker_entries": picker["entries"],
            "subject_processes": await subject_processes(request, db, ProcessSubjectKind.PARCEL, parcel.id),
            "cloud_picker_breadcrumbs": picker["breadcrumbs"],
            "cloud_picker_error": picker["error"],
            "cloud_scheduled_folder": cloud_scheduled_folder,
            "prev_parcel_id": prev_parcel_id,
            "next_parcel_id": next_parcel_id,
            "nav_query_suffix": f"?{list_query_string}" if list_query_string else "",
            "back_query_suffix": with_page(list_query_string, list_page),
        },
    )


@router.get("/{parcel_id}/edit", response_class=HTMLResponse)
async def parcel_edit_page(
    parcel_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, "members_parcels", "write")
    parcel = await _get_parcel_with_details(db, parcel_id)

    if not parcel:
        raise HTTPException(status_code=404)

    return templates.TemplateResponse(
        request, "parcels/form.html",
        {"request": request, "user": user, "parcel": parcel, **await cf.form_context(db, CustomFieldTarget.PARCEL, parcel.id)},
    )


@router.post("/{parcel_id}/edit")
async def parcel_update(
    parcel_id: str,
    request: Request,
    plot_number: str = Form(...),
    area_sqm: str = Form(""),
    latitude: str = Form(""),
    longitude: str = Form(""),
    status: str = Form("ACTIVE"),
    termination_note: str = Form(""),
    notes: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, "members_parcels", "write")
    parcel = await _get_parcel_with_details(db, parcel_id)

    if not parcel:
        raise HTTPException(status_code=404)

    area = None
    if area_sqm.strip():
        try:
            area = float(area_sqm.replace(",", "."))
        except ValueError:
            pass

    lat = None
    if latitude.strip():
        try:
            lat = float(latitude.replace(",", "."))
        except ValueError:
            pass

    lng = None
    if longitude.strip():
        try:
            lng = float(longitude.replace(",", "."))
        except ValueError:
            pass

    new_status = ParcelStatus(status) if status in [s.value for s in ParcelStatus] else parcel.status

    # Loaded before anything is written: the error path renders the
    # form straight from this session.
    custom_ctx = await cf.form_context(db, CustomFieldTarget.PARCEL, parcel_id)
    try:
        await update_parcel(
            db, parcel, acting_user=user,
            plot_number=plot_number, area_sqm=area, latitude=lat, longitude=lng, status=new_status,
            termination_note=termination_note, notes=notes,
        )
        await cf.save_form_values(db, CustomFieldTarget.PARCEL, parcel_id, await request.form(), user.id)
    except ServiceError as e:
        return templates.TemplateResponse(
            request, "parcels/form.html",
            {"request": request, "user": user, "parcel": parcel, "error": t_for(request, e.key, **e.params), **custom_ctx},
            status_code=e.http_status,
        )

    await db.commit()
    return RedirectResponse(f"/parcels/{parcel_id}", status_code=302)


@router.post("/{parcel_id}/permanently-delete")
async def parcel_permanently_delete(
    parcel_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Irrevocably deletes a parcel from the database -- unlike the
    "Deleted" status (soft-delete), which preserves history. Intended
    for accidentally created test/demo records, not for normal operation.
    Requires "delete" on members_parcels.
    """
    await require_permission(request, db, "members_parcels", "delete")

    parcel = await _get_parcel_with_details(db, parcel_id)
    if not parcel:
        raise HTTPException(status_code=404)

    await db.delete(parcel)
    await db.commit()
    import urllib.parse
    message = urllib.parse.quote(
        t_for(request, "parcels.list.delete_permanently_message", plot_number=parcel.plot_number)
    )
    return RedirectResponse(f"/parcels/?message={message}", status_code=302)


# ---------------------------------------------------------------------------
# Member assignment
# ---------------------------------------------------------------------------

@router.post("/{parcel_id}/member/assign")
async def member_assign(
    parcel_id: str,
    request: Request,
    member_id: str = Form(...),
    is_invoice_address: bool = Form(False),
    assigned_from: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "members_parcels", "write")

    await assign_member(
        db, parcel_id, member_id,
        is_invoice_address=is_invoice_address,
        assigned_from=(date.fromisoformat(assigned_from) if assigned_from else None),
    )
    await db.commit()
    return RedirectResponse(f"/parcels/{parcel_id}", status_code=302)


@router.get("/{parcel_id}/member/{assignment_id}/edit", response_class=HTMLResponse)
async def member_assignment_edit_page(
    parcel_id: str,
    assignment_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, "members_parcels", "write")

    result = await db.execute(
        select(MemberParcel)
        .options(selectinload(MemberParcel.member))
        .where(MemberParcel.id == assignment_id, MemberParcel.parcel_id == parcel_id)
    )
    assignment = result.scalar_one_or_none()
    if not assignment:
        raise HTTPException(status_code=404, detail=t_for(request, "parcels.errors.assignment_not_found"))

    parcel = await _get_parcel_with_details(db, parcel_id)

    return templates.TemplateResponse(
        request, "parcels/assignment_form.html",
        {
            "request": request,
            "user": user,
            "assignment": assignment,
            "parcel": parcel,
            # Issue #355: the form only locks the invoice-address box for a
            # tenancy that has really ended (MemberParcel.is_former), not for
            # a notice with a future end date.
            "today_iso": date.today().isoformat(),
        },
    )


@router.post("/{parcel_id}/member/{assignment_id}/edit")
async def member_assignment_update(
    parcel_id: str,
    assignment_id: str,
    request: Request,
    is_invoice_address: bool = Form(False),
    assigned_from: str = Form(""),
    assigned_until: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "members_parcels", "write")

    result = await db.execute(
        select(MemberParcel).where(
            MemberParcel.id == assignment_id, MemberParcel.parcel_id == parcel_id
        )
    )
    assignment = result.scalar_one_or_none()
    if not assignment:
        raise HTTPException(status_code=404, detail=t_for(request, "parcels.errors.assignment_not_found"))

    await update_assignment(
        db, assignment,
        is_invoice_address=is_invoice_address,
        assigned_from=(date.fromisoformat(assigned_from) if assigned_from.strip() else None),
        assigned_until=(date.fromisoformat(assigned_until) if assigned_until.strip() else None),
    )
    await db.commit()
    await deactivate_if_vacant(db, parcel_id)
    return RedirectResponse(f"/parcels/{parcel_id}", status_code=302)


@router.post("/{parcel_id}/member/{assignment_id}/remove")
async def member_remove(
    parcel_id: str,
    assignment_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Ends a tenant assignment (sets assigned_until), but does NOT delete
    it from the database -- so the history stays intact (who was a
    tenant of this parcel, from when to when).
    """
    await require_permission(request, db, "members_parcels", "write")
    result = await db.execute(
        select(MemberParcel).where(
            MemberParcel.id == assignment_id,
            MemberParcel.parcel_id == parcel_id,
        )
    )
    assignment = result.scalar_one_or_none()
    if assignment and await end_assignment(db, assignment):
        await db.commit()
        await deactivate_if_vacant(db, parcel_id)
    return RedirectResponse(f"/parcels/{parcel_id}", status_code=302)


@router.post("/{parcel_id}/member/{assignment_id}/delete-history")
async def former_assignment_delete(
    parcel_id: str,
    assignment_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Fully deletes a historical (already-ended) tenant entry from the
    database -- unlike /remove above, which only sets assigned_until
    and deliberately preserves history. For genuine data cleanup (a
    typo in the assignment, an accidental duplicate assignment, etc.),
    not for a normal "tenant change." Only for
    already-ended assignments (assigned_until set) -- an active
    assignment must first be ended via /remove, so this endpoint can't
    be used as a bypass for that. Requires "delete" on members_parcels
    (ADMIN/BOARD always qualify, see app/permissions.py).
    """
    await require_permission(request, db, "members_parcels", "delete")
    result = await db.execute(
        select(MemberParcel).where(
            MemberParcel.id == assignment_id,
            MemberParcel.parcel_id == parcel_id,
        )
    )
    assignment = result.scalar_one_or_none()
    if not assignment:
        raise HTTPException(status_code=404, detail=t_for(request, "parcels.errors.assignment_not_found"))

    try:
        await delete_assignment_history(db, assignment)
    except ServiceError as e:
        raise HTTPException(status_code=e.http_status, detail=t_for(request, e.key, **e.params))

    await db.commit()
    return RedirectResponse(f"/parcels/{parcel_id}", status_code=302)


# ---------------------------------------------------------------------------
# Cloud storage connector (Nextcloud): board/admin browse, upload, and
# download for a parcel's configured folder. See app/cloud_storage.py
# and app/parcel_cloud_folders.py. Board/admin only -- member access to
# the actual files is granted separately, directly in Nextcloud.
# ---------------------------------------------------------------------------

def _form_date(value: str) -> Optional[date]:
    try:
        return date.fromisoformat(value) if value.strip() else None
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid date")


@router.post("/{parcel_id}/agreements")
@router.post("/{parcel_id}/agreements/{agreement_id}")
async def parcel_agreement_save(
    parcel_id: str, request: Request, agreement_id: str = "", text: str = Form(""),
    valid_from: str = Form(""), ended_on: str = Form(""), db: AsyncSession = Depends(get_db),
):
    """Adds a special agreement or changes one, also to end it (ADR 0164)."""
    user = await require_permission(request, db, "members_parcels", "write")
    if await db.get(Parcel, parcel_id) is None:
        raise HTTPException(status_code=404, detail=t_for(request, "parcels.errors.parcel_not_found"))
    try:
        agreement = await get_agreement(db, parcel_id, agreement_id) if agreement_id else None
        await save_agreement(db, parcel_id, text=text, valid_from=_form_date(valid_from),
                             ended_on=_form_date(ended_on), user_id=user.id, agreement=agreement)
    except ServiceError as e:
        return RedirectResponse(f"/parcels/{parcel_id}?agreement_error={e.key}#agreements", status_code=303)
    await db.commit()
    return RedirectResponse(f"/parcels/{parcel_id}#agreements", status_code=303)


@router.post("/{parcel_id}/deposits", dependencies=[Depends(require_module("deposits"))])
@router.post("/{parcel_id}/deposits/{deposit_id}", dependencies=[Depends(require_module("deposits"))])
async def parcel_deposit_save(
    parcel_id: str, request: Request, deposit_id: str = "", amount: str = Form(""),
    valid_from: str = Form(""), ended_on: str = Form(""), db: AsyncSession = Depends(get_db),
):
    """Records the deposit agreed with the leaseholders or changes it (ADR 0165)."""
    user = await require_permission(request, db, "members_parcels", "write")
    if await db.get(Parcel, parcel_id) is None:
        raise HTTPException(status_code=404, detail=t_for(request, "parcels.errors.parcel_not_found"))
    try:
        deposit = await get_deposit(db, parcel_id, deposit_id) if deposit_id else None
        await save_deposit(db, parcel_id, amount=amount, valid_from=_form_date(valid_from),
                           ended_on=_form_date(ended_on), user_id=user.id, deposit=deposit)
    except ServiceError as e:
        return RedirectResponse(f"/parcels/{parcel_id}?deposit_error={e.key}#deposit", status_code=303)
    await db.commit()
    return RedirectResponse(f"/parcels/{parcel_id}#deposit", status_code=303)


@router.post("/{parcel_id}/cloud-folder", dependencies=[Depends(require_module("cloud_storage"))])
async def parcel_cloud_folder_set(
    parcel_id: str,
    request: Request,
    relative_path: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    user = await require_admin(request, db)
    try:
        await set_active_folder(db, parcel_id, relative_path, set_by_user_id=user.id)
    except InvalidCloudPathError as e:
        message = urlquote(str(e))
        return RedirectResponse(f"/parcels/{parcel_id}?cloud_error={message}", status_code=303)
    return RedirectResponse(f"/parcels/{parcel_id}?cloud_folder_saved=1", status_code=303)


@router.get("/{parcel_id}/cloud-folder/picker", dependencies=[Depends(require_module("cloud_storage"))])
async def parcel_cloud_folder_picker(parcel_id: str, request: Request, path: str = "", db: AsyncSession = Depends(get_db)):
    """The folder dialog on the parcel page: one folder level as JSON
    (directories only), same data and same board/admin check as the
    server-rendered ?cloud_pick=1 picker it enhances."""
    await require_admin(request, db)
    picker = await browse_folder_picker(
        db, path,
        root_label=t_for(request, "parcels.detail.cloud_picker_root_label"),
        not_configured_message=t_for(request, "parcels.detail.cloud_not_configured"),
    )
    return JSONResponse({
        "path": picker["path"],
        "breadcrumbs": picker["breadcrumbs"],
        "folders": None if picker["entries"] is None else sorted((e.name for e in picker["entries"]), key=str.lower),
        "error": picker["error"],
    }, headers={"Cache-Control": "private, no-store"})


@router.post("/{parcel_id}/cloud-folder/upload", dependencies=[Depends(require_module("cloud_storage"))])
async def parcel_cloud_file_upload(
    parcel_id: str,
    request: Request,
    file: UploadFile = File(...),
    cloud_path: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    await require_admin(request, db)

    folder = await get_active_folder(db, parcel_id)
    if not folder:
        raise HTTPException(status_code=404, detail=t_for(request, "parcels.detail.cloud_no_active_folder"))

    provider = await get_cloud_storage_provider(db)
    if provider is None:
        raise HTTPException(status_code=400, detail=t_for(request, "parcels.detail.cloud_not_configured"))

    # Issue #201: upload into the subfolder currently being browsed, not
    # always the configured folder's own root.
    browse_path = sanitize_browse_subpath(cloud_path)
    upload_folder = f"{folder.relative_path}/{browse_path}" if browse_path else folder.relative_path
    redirect_suffix = f"&cloud_path={urlquote(browse_path)}" if browse_path else ""

    try:
        content = await file.read()
        await provider.upload_file(upload_folder, file.filename, content)
    except CloudStorageError as e:
        message = urlquote(str(e))
        return RedirectResponse(f"/parcels/{parcel_id}?cloud_error={message}{redirect_suffix}", status_code=303)
    finally:
        await provider.aclose()

    return RedirectResponse(f"/parcels/{parcel_id}?cloud_upload_ok=1{redirect_suffix}", status_code=303)


@router.get("/{parcel_id}/cloud-folder/download", dependencies=[Depends(require_module("cloud_storage"))])
async def parcel_cloud_file_download(
    parcel_id: str,
    request: Request,
    filename: str,
    cloud_path: str = "",
    db: AsyncSession = Depends(get_db),
):
    await require_admin(request, db)

    folder = await get_active_folder(db, parcel_id)
    if not folder:
        raise HTTPException(status_code=404, detail=t_for(request, "parcels.detail.cloud_no_active_folder"))

    provider = await get_cloud_storage_provider(db)
    if provider is None:
        raise HTTPException(status_code=400, detail=t_for(request, "parcels.detail.cloud_not_configured"))

    # Issue #201: filename alone is only unique within the currently
    # browsed subfolder, not the whole configured folder tree.
    browse_path = sanitize_browse_subpath(cloud_path)
    download_folder = f"{folder.relative_path}/{browse_path}" if browse_path else folder.relative_path

    try:
        content = await provider.download_file(download_folder, filename)
    except CloudStorageError as e:
        raise HTTPException(status_code=502, detail=str(e))
    finally:
        await provider.aclose()

    return Response(
        content=content, media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{urlquote(filename)}"'},
    )


# ---------------------------------------------------------------------------
# CSV-Export
# ---------------------------------------------------------------------------

@router.get("/export/csv")
async def parcels_export_csv(
    request: Request,
    parcel_ids: List[str] = Query(default=[]),
    search: str = "",
    status_filter: str = "",
    cf_field: str = "",
    cf_value: str = "",
    db: AsyncSession = Depends(get_db),
):
    """The parcels of the list's filter (every parcel without one), or
    only the ones ticked on it (issue #397). The list is paged, so "all
    matching" is the filter with nothing ticked (issue #425)."""
    await require_permission(request, db, "members_parcels", "read")

    query = filtered_parcels_query(search, status_filter, cf_field, cf_value).options(
        selectinload(Parcel.member_assignments).selectinload(MemberParcel.member)
    )
    picked = clean_member_ids(parcel_ids)
    if picked:
        query = query.where(Parcel.id.in_(picked))
    result = await db.execute(query)
    parcels = result.scalars().all()
    # Issue #443: one column per custom field, after the fixed ones.
    custom_columns = await cf.csv_columns(db, CustomFieldTarget.PARCEL)
    custom_values = await cf.csv_values(db, CustomFieldTarget.PARCEL, [p.id for p in parcels])

    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow([
        "Gartennummer", "Fläche (qm)", "Breitengrad", "Längengrad", "Status",
        "Kündigungsnotiz",
        "Mitglieder (Rechnungsadresse zuerst)", "Notizen"
    ] + [csv_safe(header) for _, header in custom_columns])

    for p in parcels:
        members_str = "; ".join(
            f"{z.member.full_name}{'*' if z.is_invoice_address else ''}"
            for z in sorted(p.member_assignments, key=lambda z: (not z.is_invoice_address, z.member.full_name))
        )
        writer.writerow([
            csv_safe(p.plot_number),
            str(p.area_sqm).replace(".", ",") if p.area_sqm else "",
            str(p.latitude).replace(".", ",") if p.latitude else "",
            str(p.longitude).replace(".", ",") if p.longitude else "",
            p.status.value,
            csv_safe(p.termination_note or ""),
            csv_safe(members_str),
            csv_safe(p.notes or ""),
        ] + [csv_safe(cf.csv_cell(f, custom_values.get(p.id, {}).get(f.id))) for f, _ in custom_columns])

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=parcels.csv"},
    )


# ---------------------------------------------------------------------------
# CSV import
# ---------------------------------------------------------------------------

CSV_IMPORT_PREVIEW_ROWS = 5
PARCELS_IMPORT_TARGET_FIELDS = ["plot_number", "area_sqm", "latitude", "longitude", "status", "notes"]
PARCELS_IMPORT_FIELD_ALIASES = {
    "plot_number": {"gartennummer", "plot number", "parcel number", "parzellennummer"},
    "area_sqm": {"fläche (qm)", "flaeche (qm)", "area", "area (sqm)", "area (m2)"},
    "latitude": {"breitengrad", "latitude", "lat"},
    "longitude": {"längengrad", "laengengrad", "longitude", "lng", "lon"},
    "status": {"status"},
    "notes": {"notizen", "notes", "note"},
}


@router.post("/import/preview", response_class=HTMLResponse)
async def parcels_import_preview(
    request: Request,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """Step 1 of the column-mapping wizard (ADR 0062's pattern,
    generalized here -- see docs/ADR/0083): detects the header row and
    lets the user map each column to a Parcella field before anything
    is written. The raw CSV round-trips to step 2 as a hidden base64
    field, not server-side session state."""
    await require_permission(request, db, "members_parcels", "write")

    content = await file.read()
    text = decode_csv_upload(content)
    delimiter = sniff_csv_delimiter(text)

    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows = list(reader)
    if not rows:
        message = t_for(request, "parcels.list.csv_empty_error")
        return RedirectResponse(f"/parcels/?error={urlquote(message)}", status_code=303)
    headers = [h.strip() for h in rows[0]]
    preview_rows = rows[1:1 + CSV_IMPORT_PREVIEW_ROWS]
    custom_targets, custom_labels, custom_aliases = await cf.import_targets(db, CustomFieldTarget.PARCEL)
    default_mapping = guess_column_mapping(headers, {**PARCELS_IMPORT_FIELD_ALIASES, **custom_aliases})

    return templates.TemplateResponse(request, "parcels/import_preview.html", {
        "request": request,
        "headers": headers, "preview_rows": preview_rows, "custom_labels": custom_labels,
        "default_mapping": default_mapping, "target_fields": PARCELS_IMPORT_TARGET_FIELDS + custom_targets,
        "csv_content_b64": base64.b64encode(content).decode("ascii"), "delimiter": delimiter,
    })


@router.post("/import/finalize")
async def parcels_import_finalize(
    request: Request,
    csv_content_b64: str = Form(...), delimiter: str = Form(";"),
    db: AsyncSession = Depends(get_db),
):
    """Step 2: applies the confirmed column mapping and runs the same
    row logic the old fixed-header importer used -- plot_number as the
    sole dedup key, comma-decimal float parsing, status coercion -- are
    unchanged, just fed from the mapped dict instead of a literal
    DictReader header lookup."""
    user = await require_permission(request, db, "members_parcels", "write")

    form = await request.form()
    custom_targets, _, _ = await cf.import_targets(db, CustomFieldTarget.PARCEL)
    column_mapping = parse_column_mapping(form, PARCELS_IMPORT_TARGET_FIELDS + custom_targets)
    if "plot_number" not in column_mapping.values():
        message = t_for(request, "parcels.list.csv_mapping_required_error")
        return RedirectResponse(f"/parcels/?error={urlquote(message)}", status_code=303)
    rows = parse_mapped_csv_rows(csv_content_b64, delimiter, column_mapping)

    created = 0
    skipped = 0
    missing_plot_number = 0
    custom_updated = 0
    custom_errors = []

    async def import_custom(parcel_id: str, row_number: int) -> bool:
        """Issue #443: the row's custom-field columns, only the filled-in ones."""
        try:
            return await cf.import_values(db, CustomFieldTarget.PARCEL, parcel_id, cf.import_cells(values), user.id)
        except ServiceError as e:
            custom_errors.append(t_for(request, "custom_fields.csv_row_error", row=row_number,
                                       message=t_for(request, e.key, **e.params)))
            return False

    for row_number, values in enumerate(rows, start=2):
        plot_number = (values.get("plot_number") or "").strip().upper()
        if not plot_number:
            missing_plot_number += 1
            continue

        existing = (await db.execute(
            select(Parcel).where(Parcel.plot_number == plot_number)
        )).scalar_one_or_none()
        if existing:
            # The parcel's own fields stay as they are; its custom fields
            # can still be filled in from the file (e.g. a pool survey).
            skipped += 1
            if await import_custom(existing.id, row_number):
                custom_updated += 1
            continue

        area = None
        area_str = (values.get("area_sqm") or "").replace(",", ".").strip()
        if area_str:
            try:
                area = float(area_str)
            except ValueError:
                pass

        lat = None
        lat_str = (values.get("latitude") or "").replace(",", ".").strip()
        if lat_str:
            try:
                lat = float(lat_str)
            except ValueError:
                pass

        lng = None
        lng_str = (values.get("longitude") or "").replace(",", ".").strip()
        if lng_str:
            try:
                lng = float(lng_str)
            except ValueError:
                pass

        status_str = (values.get("status") or "ACTIVE").strip().upper()
        status = ParcelStatus.ACTIVE
        if status_str in [s.value for s in ParcelStatus]:
            status = ParcelStatus(status_str)

        parcel = Parcel(
            plot_number=plot_number,
            area_sqm=area,
            latitude=lat,
            longitude=lng,
            status=status,
            notes=(values.get("notes") or "").strip() or None,
        )
        db.add(parcel)
        await db.flush()
        await import_custom(parcel.id, row_number)
        created += 1

    await db.commit()

    message = t_for(request, "parcels.list.csv_import_summary", created=created, skipped=skipped)
    if missing_plot_number:
        message += t_for(request, "parcels.list.csv_import_missing_plot_number", count=missing_plot_number)
    if custom_updated:
        message += t_for(request, "custom_fields.csv_existing_updated", count=custom_updated)
    if custom_errors:
        message += t_for(request, "custom_fields.csv_errors_suffix", count=len(custom_errors)) + " – " + " | ".join(custom_errors[:3])

    import urllib.parse
    return RedirectResponse(
        f"/parcels/?message={urllib.parse.quote(message)}",
        status_code=302,
    )
