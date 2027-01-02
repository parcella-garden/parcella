"""
Members router: list, create, edit, CSV import/export.
"""
import base64
import csv
import io
import itertools
import re
import urllib.parse
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Request, Form, Depends, UploadFile, File, HTTPException, Query
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.database import get_db, active_member_filter, current_tenant_filter
from app.csv_utils import (
    csv_safe,
    decode_csv_upload,
    sniff_csv_delimiter,
    guess_column_mapping,
    parse_column_mapping,
    parse_mapped_csv_rows,
)
from app.member_filters import MemberListFilter
from app.paging import page_of, paginate, with_page
from app.models import Member, MemberPhone, MemberEmail, MemberParcel, MemberTag, Parcel
from app.models import ProcessSubjectKind
from app.routers.processes import subject_processes
from app.routers.signatures import signature_panel
from app.services.parcel_agreements import agreements_for
from app.services.errors import ServiceError
from app.services import custom_fields as cf
from app.models import CustomFieldTarget
from app.module_flags import require_module
from app.permissions import has_permission, require_permission
from app.i18n import AVAILABLE_LANGUAGES, t_for, load_current_language
from app.branding import load_branding
from app.pdf_chrome import load_org_footer_context
from app.meeting_signin_sheet import render_meeting_signin_sheet_pdf
from app.services.external_contacts import (
    contact_person_choices, contact_person_links, contact_person_tag, link_member, unlink_member,
)
from app.services.members import (
    create_member, update_member, soft_delete_member,
    add_phone, remove_phone, add_email, remove_email,
    list_tags, tag_member, untag_member, rename_tag, delete_tag, count_tag_members, set_member_tags, set_tag_translations,
)

router = APIRouter(prefix="/members", tags=["members"])
from app.templating import templates


async def _get_member_with_details(db: AsyncSession, member_id: str) -> Optional[Member]:
    result = await db.execute(
        select(Member)
        .options(
            selectinload(Member.phone_numbers),
            selectinload(Member.email_addresses),
            selectinload(Member.parcel_assignments).selectinload(MemberParcel.parcel),
            selectinload(Member.tags),
        )
        .where(Member.id == member_id, Member.deleted_at.is_(None))
    )
    return result.scalar_one_or_none()


@router.get("/", response_class=HTMLResponse)
async def members_list(
    request: Request,
    filters: MemberListFilter = Depends(MemberListFilter.from_query),
    page: int = Query(1, ge=1),
    db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, "members_parcels", "read")

    query = filters.apply().options(
        selectinload(Member.email_addresses),
        selectinload(Member.parcel_assignments).selectinload(MemberParcel.parcel),
        selectinload(Member.tags),
    )

    # Issue #425: page is not part of MemberListFilter -- that one is
    # stored with announcements, a page number means nothing there.
    members_page = await paginate(db, query, page)
    all_tags = await list_tags(db)

    return templates.TemplateResponse(
        request, "members/list.html",
        {
            "request": request,
            "user": user,
            "members": members_page.items,
            "page": members_page,
            "search": filters.search,
            "include_inactive": filters.include_inactive,
            "active_only": filters.active_only,
            "email_info_only": filters.email_info_only,
            "tag": filters.tag,
            "all_tags": all_tags,
            "list_query_string": filters.query_string(),
            # Issue #337: members ticked by hand; the pick form carries the
            # rest of the filter, so export / "write to" see the same list.
            "filter_without_ids": filters.without_ids(),
            "picked_ids": set(filters.ids),
            # The picked field comes from the request itself: without a value
            # yet it isn't part of the filter, but the value control must show.
            "cf_field": request.query_params.get("cf_field", "")[:36], "cf_value": filters.cf_value,
            **await cf.filter_context(db, CustomFieldTarget.MEMBER, request.query_params.get("cf_field", "")[:36]),
        },
    )


# ---------------------------------------------------------------------------
# General-meeting sign-in sheet (PDF): current members, grouped by
# parcel, one signature line each. Not gated by a module flag -- same
# permission level as the member list itself (members_parcels read),
# since it's just another view onto the same data, not a separate
# feature area with its own security surface.
# ---------------------------------------------------------------------------

@router.get("/signin-sheet", response_class=HTMLResponse)
async def signin_sheet_form(request: Request, db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, "members_parcels", "read")
    default_headline = f"General meeting on {date.today().isoformat()}"
    return templates.TemplateResponse(request, "members/signin_sheet.html", {
        "request": request, "user": user, "default_headline": default_headline,
    })


@router.post("/signin-sheet")
async def signin_sheet_generate(request: Request, db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, "members_parcels", "read")
    form = await request.form()
    headline = (form.get("headline") or "").strip()
    if not headline:
        headline = f"General meeting on {date.today().isoformat()}"

    # Current residents only (assigned_until IS NULL or in the future --
    # same "who lives here right now" definition used elsewhere, e.g. the
    # announcement email channel), same active-membership filter as the
    # member list itself. Already sorted by parcel then name, so grouping
    # consecutive rows below doesn't need to re-sort.
    result = await db.execute(
        select(Parcel.plot_number, Member.first_name, Member.last_name)
        .join(MemberParcel, MemberParcel.parcel_id == Parcel.id)
        .join(Member, Member.id == MemberParcel.member_id)
        .where(current_tenant_filter(), active_member_filter())
        .order_by(Parcel.plot_number, Member.last_name, Member.first_name)
    )
    rows = result.all()

    parcel_members = [
        (plot_number, [f"{first_name} {last_name}" for _, first_name, last_name in group])
        for plot_number, group in itertools.groupby(rows, key=lambda row: row[0])
    ]

    branding = await load_branding(db)
    logo_path = Path("app" + branding["logo_url"]) if branding["logo_url"] else None
    language = await load_current_language(db)
    footer_context = await load_org_footer_context(db, branding["club_name"])

    pdf_bytes = render_meeting_signin_sheet_pdf(headline, footer_context, logo_path, parcel_members, language)

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="signin-sheet.pdf"'},
    )


async def _sync_form_tags(request: Request, db: AsyncSession, member_id: str) -> bool:
    """Applies the member form's tag section, if the form had one
    (hidden tags_present marker -- a post without it leaves tags alone).
    Returns False on an invalid new tag name; the caller then saves the
    rest and sends the user back to the form."""
    form = await request.form()
    if form.get("tags_present") != "1":
        return True
    try:
        await set_member_tags(db, member_id, tag_ids=form.getlist("tag_ids"), new_names=form.get("new_tags", ""))
    except ServiceError:
        await db.commit()
        return False
    return True


async def _save_custom_fields(request: Request, db: AsyncSession, member_id: str, user_id: str) -> Optional[str]:
    """The form's custom-field card (issue #443). Returns the error message
    if a value doesn't fit; nothing of this save is kept then."""
    try:
        await cf.save_form_values(db, CustomFieldTarget.MEMBER, member_id, await request.form(), user_id)
    except ServiceError as e:
        await db.rollback()
        return t_for(request, e.key, **e.params)
    return None


@router.get("/new", response_class=HTMLResponse)
async def member_new_page(request: Request, error: str = "", db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, "members_parcels", "write")
    return templates.TemplateResponse(
        request, "members/form.html",
        {"request": request, "user": user, "member": None, "all_tags": await list_tags(db), "fehler": error[:300],
         **await cf.form_context(db, CustomFieldTarget.MEMBER, None)},
    )


@router.post("/new")
async def member_create(
    request: Request,
    first_name: str = Form(...),
    last_name: str = Form(...),
    street: str = Form(""),
    postal_code: str = Form(""),
    city: str = Form(""),
    date_of_birth: str = Form(""),
    iban: str = Form(""),
    member_since: str = Form(""),
    member_until: str = Form(""),
    email_notifications: bool = Form(False),
    birthday_present_declined: bool = Form(False),
    email: str = Form(""),
    phone: str = Form(""),
    notes: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, "members_parcels", "write")

    def parse_date(s: str) -> Optional[date]:
        if s:
            try:
                return date.fromisoformat(s)
            except ValueError:
                pass
        return None

    member = await create_member(
        db,
        first_name=first_name, last_name=last_name, street=street,
        postal_code=postal_code, city=city, date_of_birth=parse_date(date_of_birth),
        iban=iban, member_since=parse_date(member_since), member_until=parse_date(member_until),
        email_notifications=email_notifications,
        birthday_present_declined=birthday_present_declined, notes=notes,
    )
    if email.strip():
        await add_email(db, member.id, address=email.strip(), is_primary=True)
    if phone.strip():
        await add_phone(db, member.id, number=phone.strip(), is_primary=True)
    error = await _save_custom_fields(request, db, member.id, user.id)
    if error:
        return RedirectResponse(f"/members/new?error={urllib.parse.quote(error)}", status_code=303)
    if not await _sync_form_tags(request, db, member.id):
        return RedirectResponse(f"/members/{member.id}/edit", status_code=303)
    await db.commit()

    return RedirectResponse(f"/members/{member.id}", status_code=302)


# ---------------------------------------------------------------------------
# Tags (issue #241, ADR 0093): free-form labels on members, filterable on
# the list. The management page is registered before /{member_id} so
# "/members/tags" isn't taken for a member id.
# ---------------------------------------------------------------------------

def _redirect_with_error(request: Request, url: str, error: ServiceError) -> RedirectResponse:
    message = t_for(request, error.key, **error.params)
    return RedirectResponse(f"{url}?error={urllib.parse.quote(message)}", status_code=303)


async def _get_tag_or_404(db: AsyncSession, tag_id: str) -> MemberTag:
    tag = await db.get(MemberTag, tag_id)
    if tag is None:
        raise HTTPException(status_code=404)
    return tag


@router.get("/tags", response_class=HTMLResponse)
async def tags_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, "members_parcels", "read")
    return templates.TemplateResponse(request, "members/tags.html", {
        "request": request, "user": user,
        "tags": await list_tags(db), "member_counts": await count_tag_members(db),
        "languages": AVAILABLE_LANGUAGES,
    })


@router.post("/tags/{tag_id}/rename")
async def tag_rename(tag_id: str, request: Request, name: str = Form(""), db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, "members_parcels", "write")
    tag = await _get_tag_or_404(db, tag_id)
    try:
        await rename_tag(db, tag, name)
    except ServiceError as e:
        await db.rollback()
        return _redirect_with_error(request, "/members/tags", e)
    await db.commit()
    return RedirectResponse("/members/tags", status_code=303)


@router.post("/tags/{tag_id}/translations")
async def tag_translations(tag_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, "members_parcels", "write")
    tag = await _get_tag_or_404(db, tag_id)
    form = await request.form()
    try:
        await set_tag_translations(db, tag, {lang: form.get(f"name_{lang}", "") for lang in AVAILABLE_LANGUAGES})
    except ServiceError as e:
        await db.rollback()
        return _redirect_with_error(request, "/members/tags", e)
    await db.commit()
    return RedirectResponse("/members/tags", status_code=303)


@router.post("/tags/{tag_id}/delete")
async def tag_delete(tag_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, "members_parcels", "delete")
    await delete_tag(db, await _get_tag_or_404(db, tag_id))
    await db.commit()
    return RedirectResponse("/members/tags", status_code=303)


@router.post("/{member_id}/tags/add")
async def member_tag_add(
    member_id: str, request: Request,
    tag_id: str = Form(""), name: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    """Either pick an existing tag (tag_id) or type a name -- a new
    name creates the tag. A typed name wins over the dropdown."""
    await require_permission(request, db, "members_parcels", "write")
    if not await _get_member_with_details(db, member_id):
        raise HTTPException(status_code=404, detail=t_for(request, "members.errors.member_not_found"))
    try:
        if name.strip():
            await tag_member(db, member_id, name=name)
        else:
            await tag_member(db, member_id, tag_id=tag_id or None, name=name)
    except ServiceError as e:
        await db.rollback()
        return _redirect_with_error(request, f"/members/{member_id}", e)
    await db.commit()
    return RedirectResponse(f"/members/{member_id}", status_code=303)


@router.post("/{member_id}/tags/{tag_id}/remove")
async def member_tag_remove(member_id: str, tag_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, "members_parcels", "write")
    await untag_member(db, member_id, tag_id)
    await db.commit()
    return RedirectResponse(f"/members/{member_id}", status_code=303)


@router.get("/{member_id}", response_class=HTMLResponse)
async def member_detail(
    member_id: str,
    request: Request,
    filters: MemberListFilter = Depends(MemberListFilter.from_query),
    db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, "members_parcels", "read")
    member = await _get_member_with_details(db, member_id)

    if not member:
        raise HTTPException(status_code=404, detail=t_for(request, "members.errors.member_not_found"))

    # All active parcels, for assignment
    parcels_result = await db.execute(
        select(Parcel).order_by(Parcel.plot_number)
    )
    all_parcels = parcels_result.scalars().all()

    # Previous/Next buttons (issue #202): walk the same filtered, ordered
    # ID list the list page itself would show, so paging through e.g.
    # /members/?include_inactive=true stays within that same set instead of
    # falling back to every member. If the current member isn't in that
    # set at all (filter changed since the list was loaded, or the
    # member was edited out of it), no prev/next is shown rather than
    # guessing.
    ordered_ids = (
        await db.scalars(
            filters.apply().with_only_columns(Member.id)
        )
    ).all()
    prev_member_id = None
    next_member_id = None
    list_page = 1
    if member_id in ordered_ids:
        idx = ordered_ids.index(member_id)
        list_page = page_of(idx)
        if idx > 0:
            prev_member_id = ordered_ids[idx - 1]
        if idx < len(ordered_ids) - 1:
            next_member_id = ordered_ids[idx + 1]
    list_query_string = filters.query_string()
    all_tags = await list_tags(db)

    # Contact persons (ADR 0161) are external contacts: their permission applies.
    contacts_ctx = {"contact_persons": None}
    if request.state.module_flags.get("external_contacts") and has_permission(
        request.state.permissions, "external_contacts", "read"
    ):
        contacts_ctx = {
            "contact_persons": await contact_person_links(db, member_ids=[member_id]),
            "contact_person_choices": await contact_person_choices(db, member_id),
            "contact_person_tag": await contact_person_tag(db),
        }

    tenancies = [a for a in member.parcel_assignments if not a.is_former]
    agreements = [a for a in await agreements_for(db, [t.parcel_id for t in tenancies])
                  if not a.is_former and any(a.concerns(t) for t in tenancies)]

    return templates.TemplateResponse(
        request, "members/detail.html",
        {
            **contacts_ctx,
            "agreements": agreements,
            "request": request,
            "user": user,
            "member": member,
            "all_parcels": all_parcels,
            "all_tags": all_tags,
            "prev_member_id": prev_member_id,
            "next_member_id": next_member_id,
            "nav_query_suffix": f"?{list_query_string}" if list_query_string else "",
            # "Back to list" lands on the page this member is on (issue #425).
            "back_query_suffix": with_page(list_query_string, list_page),
            "subject_processes": await subject_processes(request, db, ProcessSubjectKind.MEMBER, member.id),
            "custom_field_rows": await cf.view_rows(db, CustomFieldTarget.MEMBER, member.id),
            "signatures": await signature_panel(request, db, user, member=member),
            # Issue #344: "Write to this member" starts the same targeted
            # message as ticking one row on /members/ (issue #337). A
            # former member is only found by the inactive filter.
            "write_audience_query": MemberListFilter(
                include_inactive=not member.is_active, ids=(member.id,),
            ).query_string(),
        },
    )


@router.post("/{member_id}/contacts/add", dependencies=[Depends(require_module("external_contacts"))])
async def contact_person_add(
    member_id: str, request: Request, contact_id: str = Form(""), remark: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "members_parcels", "write")
    await require_permission(request, db, "external_contacts", "read")
    try:
        await link_member(db, member_id, contact_id, remark)
    except ServiceError as e:
        message = urllib.parse.quote(t_for(request, e.key, **e.params))
        return RedirectResponse(f"/members/{member_id}?error={message}", status_code=303)
    await db.commit()
    return RedirectResponse(f"/members/{member_id}#contacts", status_code=303)


@router.post("/{member_id}/contacts/{contact_id}/remove", dependencies=[Depends(require_module("external_contacts"))])
async def contact_person_remove(member_id: str, contact_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, "members_parcels", "write")
    await require_permission(request, db, "external_contacts", "read")
    await unlink_member(db, member_id, contact_id)
    await db.commit()
    return RedirectResponse(f"/members/{member_id}#contacts", status_code=303)


@router.get("/{member_id}/edit", response_class=HTMLResponse)
async def member_edit_page(
    member_id: str,
    request: Request,
    error: str = "",
    db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, "members_parcels", "write")
    member = await _get_member_with_details(db, member_id)

    if not member:
        raise HTTPException(status_code=404, detail=t_for(request, "members.errors.member_not_found"))

    return templates.TemplateResponse(
        request, "members/form.html",
        {"request": request, "user": user, "member": member, "all_tags": await list_tags(db), "fehler": error[:300],
         **await cf.form_context(db, CustomFieldTarget.MEMBER, member.id)},
    )


@router.post("/{member_id}/edit")
async def member_update(
    member_id: str,
    request: Request,
    first_name: str = Form(...),
    last_name: str = Form(...),
    street: str = Form(""),
    postal_code: str = Form(""),
    city: str = Form(""),
    date_of_birth: str = Form(""),
    iban: str = Form(""),
    member_since: str = Form(""),
    member_until: str = Form(""),
    email_notifications: bool = Form(False),
    birthday_present_declined: bool = Form(False),
    notes: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, "members_parcels", "write")
    member = await _get_member_with_details(db, member_id)

    if not member:
        raise HTTPException(status_code=404)

    def parse_date(s: str) -> Optional[date]:
        if s:
            try:
                return date.fromisoformat(s)
            except ValueError:
                pass
        return None

    await update_member(
        db, member,
        first_name=first_name, last_name=last_name, street=street,
        postal_code=postal_code, city=city, date_of_birth=parse_date(date_of_birth),
        iban=iban, member_since=parse_date(member_since), member_until=parse_date(member_until),
        email_notifications=email_notifications,
        birthday_present_declined=birthday_present_declined, notes=notes,
    )
    error = await _save_custom_fields(request, db, member_id, user.id)
    if error:
        return RedirectResponse(f"/members/{member_id}/edit?error={urllib.parse.quote(error)}", status_code=303)
    if not await _sync_form_tags(request, db, member_id):
        return RedirectResponse(f"/members/{member_id}/edit", status_code=303)
    await db.commit()
    return RedirectResponse(f"/members/{member_id}", status_code=302)


@router.post("/{member_id}/delete")
async def member_delete(
    member_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Soft-delete: sets deleted_at, removes the member from lists/search.
    Already-recorded parcel assignments, tickets, work sessions etc.
    remain unchanged -- no FK cascade, since there's no real DELETE.
    Requires "delete" on members_parcels (ADMIN/BOARD always qualify,
    see app/permissions.py)."""
    await require_permission(request, db, "members_parcels", "delete")
    member = await _get_member_with_details(db, member_id)

    if not member:
        raise HTTPException(status_code=404, detail=t_for(request, "members.errors.member_not_found"))

    await soft_delete_member(db, member)
    await db.commit()

    message = t_for(request, "members.detail.deleted_message", name=member.full_name)
    import urllib.parse
    return RedirectResponse(
        f"/members/?message={urllib.parse.quote(message)}", status_code=302
    )


# ---------------------------------------------------------------------------
# Phone / Email management
# ---------------------------------------------------------------------------

@router.post("/{member_id}/phone/add")
async def phone_add(
    member_id: str,
    request: Request,
    number: str = Form(...),
    label: str = Form(""),
    is_primary: bool = Form(False),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "members_parcels", "write")
    await add_phone(db, member_id, number=number, label=label, is_primary=is_primary)
    await db.commit()
    return RedirectResponse(f"/members/{member_id}", status_code=302)


@router.post("/{member_id}/phone/{phone_id}/delete")
async def phone_delete(
    member_id: str,
    phone_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "members_parcels", "delete")
    if await remove_phone(db, member_id, phone_id):
        await db.commit()
    return RedirectResponse(f"/members/{member_id}", status_code=302)


@router.post("/{member_id}/email/add")
async def email_add(
    member_id: str,
    request: Request,
    address: str = Form(...),
    label: str = Form(""),
    is_primary: bool = Form(False),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "members_parcels", "write")
    await add_email(db, member_id, address=address, label=label, is_primary=is_primary)
    await db.commit()
    return RedirectResponse(f"/members/{member_id}", status_code=302)


@router.post("/{member_id}/email/{email_id}/delete")
async def email_delete(
    member_id: str,
    email_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "members_parcels", "delete")
    if await remove_email(db, member_id, email_id):
        await db.commit()
    return RedirectResponse(f"/members/{member_id}", status_code=302)


# ---------------------------------------------------------------------------
# CSV export
# ---------------------------------------------------------------------------

@router.get("/export/csv")
async def members_export_csv(
    request: Request,
    filters: MemberListFilter = Depends(MemberListFilter.from_query),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "members_parcels", "read")

    # Issue #198: exports whatever the list page is currently showing,
    # not always every active member -- same filters, same query, via
    # MemberListFilter.apply() so the two can't drift apart.
    query = filters.apply().options(
        selectinload(Member.email_addresses),
        selectinload(Member.phone_numbers),
        selectinload(Member.parcel_assignments).selectinload(MemberParcel.parcel),
        selectinload(Member.tags),
    )
    result = await db.execute(query)
    members = result.scalars().all()
    # Issue #443: one column per custom field, after the fixed ones.
    custom_columns = await cf.csv_columns(db, CustomFieldTarget.MEMBER)
    custom_values = await cf.csv_values(db, CustomFieldTarget.MEMBER, [m.id for m in members])

    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow([
        "Vorname", "Nachname", "Strasse", "PLZ", "Ort",
        "Geburtsdatum", "IBAN", "Member seit", "Member bis",
        "E-Mail-Benachrichtigungen", "E-Mail-Adressen", "Telefonnummern",
        "Parzellen", "Notizen", "Tags"
    ] + [csv_safe(header) for _, header in custom_columns])

    for m in members:
        emails = "; ".join(e.address for e in m.email_addresses)
        phones = "; ".join(t.number for t in m.phone_numbers)
        parcels = "; ".join(z.parcel.plot_number for z in m.parcel_assignments)
        writer.writerow([
            csv_safe(m.first_name), csv_safe(m.last_name), csv_safe(m.street or ""),
            csv_safe(m.postal_code or ""), csv_safe(m.city or ""),
            m.date_of_birth.isoformat() if m.date_of_birth else "",
            csv_safe(m.iban or ""),
            m.member_since.isoformat() if m.member_since else "",
            m.member_until.isoformat() if m.member_until else "",
            "Ja" if m.email_notifications else "Nein",
            csv_safe(emails), csv_safe(phones), parcels,
            csv_safe(m.notes or ""),
            csv_safe("; ".join(tag.name for tag in m.tags)),
        ] + [csv_safe(cf.csv_cell(f, custom_values.get(m.id, {}).get(f.id))) for f, _ in custom_columns])

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=members.csv"},
    )


# ---------------------------------------------------------------------------
# CSV import
# ---------------------------------------------------------------------------

CSV_IMPORT_PREVIEW_ROWS = 5
MEMBERS_IMPORT_TARGET_FIELDS = [
    "first_name", "last_name", "street", "postal_code", "city",
    "date_of_birth", "iban", "member_since", "member_until",
    "email_notifications", "email_addresses", "phone_numbers", "notes",
]
MEMBERS_IMPORT_FIELD_ALIASES = {
    "first_name": {"vorname", "first name", "firstname"},
    "last_name": {"nachname", "last name", "lastname", "surname"},
    "street": {"strasse", "straße", "street", "address"},
    "postal_code": {"plz", "postal code", "zip", "zip code", "postcode"},
    "city": {"ort", "city", "town"},
    "date_of_birth": {"geburtsdatum", "date of birth", "birthdate", "dob"},
    "iban": {"iban"},
    "member_since": {"member seit", "member since", "mitglied seit"},
    "member_until": {"member bis", "member until", "mitglied bis"},
    "email_notifications": {"e-mail-benachrichtigungen", "email notifications", "email-benachrichtigungen"},
    "email_addresses": {"e-mail-adressen", "email addresses", "emails", "e-mail"},
    "phone_numbers": {"telefonnummern", "phone numbers", "phones", "telefon"},
    "notes": {"notizen", "notes", "note"},
}


def _parse_member_date(s: str) -> Optional[date]:
    s = s.strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d.%m.%y"):
        try:
            return date.fromisoformat(s) if fmt == "%Y-%m-%d" else datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


_MEMBER_IMPORT_TEXT_FIELDS = ("street", "postal_code", "city", "iban", "notes")
_MEMBER_IMPORT_DATE_FIELDS = ("date_of_birth", "member_since", "member_until")


def _member_import_fields(values: dict) -> dict:
    """The member fields one CSV row sets, names excluded. Only columns
    that are mapped *and* filled in (and, for dates, readable) appear, so
    an update never clears a field the file says nothing about (issue
    #352). Email consent likewise: only an explicit yes/no in a mapped
    column changes it."""
    fields = {}
    for name in _MEMBER_IMPORT_TEXT_FIELDS:
        value = (values.get(name) or "").strip()
        if value:
            fields[name] = value
    for name in _MEMBER_IMPORT_DATE_FIELDS:
        value = _parse_member_date(values.get(name) or "")
        if value:
            fields[name] = value
    consent = (values.get("email_notifications") or "").strip().lower()
    if consent:
        fields["email_notifications"] = consent not in ("nein", "no", "false", "0")
    return fields


_AMBIGUOUS = object()


def _import_cell_list(values: dict, name: str) -> list:
    return [part.strip() for part in (values.get(name) or "").split(";") if part.strip()]


def _phone_digits(number: str) -> str:
    """Digits only, so "0123 456-789" and "0123456789" are the same number."""
    return re.sub(r"\D", "", number or "")


def _pick_import_match(candidates: list, values: dict):
    """Which existing member a CSV row means (issue #352). `candidates`
    already share the row's name (and its date of birth, if it has one).
    None -> a new member; _AMBIGUOUS -> skip the row.

    One candidate is the match. Several are narrowed down by the row's
    email addresses, then its phone numbers: the namesake who has one of
    them is the match. Email or phone alone never match a member with a
    different name: couples often share an address."""
    if len(candidates) <= 1:
        return candidates[0] if candidates else None
    emails = {address.lower() for address in _import_cell_list(values, "email_addresses")}
    phones = {_phone_digits(number) for number in _import_cell_list(values, "phone_numbers")} - {""}
    if emails:
        by_email = [m for m in candidates if emails & {e.address.lower() for e in m.email_addresses}]
        if len(by_email) == 1:
            return by_email[0]
        if by_email:
            candidates = by_email
    if phones:
        by_phone = [m for m in candidates if phones & {_phone_digits(p.number) for p in m.phone_numbers}]
        if len(by_phone) == 1:
            return by_phone[0]
    return _AMBIGUOUS


@router.post("/import/preview", response_class=HTMLResponse)
async def members_import_preview(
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
        message = t_for(request, "members.list.csv_empty_error")
        import urllib.parse
        return RedirectResponse(f"/members/?error={urllib.parse.quote(message)}", status_code=303)
    headers = [h.strip() for h in rows[0]]
    preview_rows = rows[1:1 + CSV_IMPORT_PREVIEW_ROWS]
    custom_targets, custom_labels, custom_aliases = await cf.import_targets(db, CustomFieldTarget.MEMBER)
    default_mapping = guess_column_mapping(headers, {**MEMBERS_IMPORT_FIELD_ALIASES, **custom_aliases})

    return templates.TemplateResponse(request, "members/import_preview.html", {
        "request": request,
        "headers": headers, "preview_rows": preview_rows, "custom_labels": custom_labels,
        "default_mapping": default_mapping, "target_fields": MEMBERS_IMPORT_TARGET_FIELDS + custom_targets,
        "csv_content_b64": base64.b64encode(content).decode("ascii"), "delimiter": delimiter,
    })


@router.post("/import/finalize")
async def members_import_finalize(
    request: Request,
    csv_content_b64: str = Form(...), delimiter: str = Form(";"),
    db: AsyncSession = Depends(get_db),
):
    """Step 2: applies the confirmed column mapping and runs the same
    row logic the old fixed-header importer used -- name+DOB matching,
    update-or-create, email/phone seeding only on create -- are
    unchanged, just fed from the mapped dict instead of a literal
    DictReader header lookup."""
    user = await require_permission(request, db, "members_parcels", "write")

    form = await request.form()
    custom_targets, _, _ = await cf.import_targets(db, CustomFieldTarget.MEMBER)
    column_mapping = parse_column_mapping(form, MEMBERS_IMPORT_TARGET_FIELDS + custom_targets)
    if "first_name" not in column_mapping.values() or "last_name" not in column_mapping.values():
        message = t_for(request, "members.list.csv_mapping_required_error")
        import urllib.parse
        return RedirectResponse(f"/members/?error={urllib.parse.quote(message)}", status_code=303)
    rows = parse_mapped_csv_rows(csv_content_b64, delimiter, column_mapping)

    created = 0
    updated = 0
    errors = []

    for row_number, values in enumerate(rows, start=2):
        first_name = (values.get("first_name") or "").strip()
        last_name = (values.get("last_name") or "").strip()

        if not first_name or not last_name:
            errors.append(t_for(request, "members.list.csv_row_missing_name", row=row_number))
            continue

        # Duplicate detection: same first + last name (and the date of
        # birth, when the row has one). Several namesakes are told apart by
        # the row's email addresses or phone numbers; a row that still
        # fits more than one member is skipped. Issue #352: it used to
        # update the *first* member with that name.
        date_of_birth = _parse_member_date(values.get("date_of_birth") or "")
        existing_query = select(Member).options(
            selectinload(Member.email_addresses), selectinload(Member.phone_numbers),
        ).where(
            Member.first_name == first_name,
            Member.last_name == last_name,
            Member.deleted_at.is_(None),
        )
        if date_of_birth:
            existing_query = existing_query.where(Member.date_of_birth == date_of_birth)
        candidates = (await db.execute(existing_query)).scalars().all()
        existing = _pick_import_match(candidates, values)
        if existing is _AMBIGUOUS:
            errors.append(t_for(request, "members.list.csv_row_ambiguous_name", row=row_number,
                                name=f"{first_name} {last_name}"))
            continue

        fields = _member_import_fields(values)

        if existing:
            # Issue #352: only what the file actually says. An unmapped or
            # empty column used to clear the field (addresses, IBANs, notes)
            # and a missing consent column re-enabled emails for members
            # who had opted out.
            for k, v in fields.items():
                setattr(existing, k, v)
            member = existing
            updated += 1
        else:
            fields.setdefault("email_notifications", True)  # the model's default for new members
            member = Member(first_name=first_name, last_name=last_name, **fields)
            db.add(member)
            await db.flush()  # generate ID for sub-entries
            created += 1

        # Issue #443: custom-field columns, only the filled-in ones.
        try:
            await cf.import_values(db, CustomFieldTarget.MEMBER, member.id, cf.import_cells(values), user.id)
        except ServiceError as e:
            errors.append(t_for(request, "custom_fields.csv_row_error", row=row_number, message=t_for(request, e.key, **e.params)))

        # Email addresses (semicolon-separated in one cell)
        emails_str = (values.get("email_addresses") or "").strip()
        if emails_str and not existing:
            for i, email_address in enumerate(emails_str.split(";")):
                email_address = email_address.strip().lower()
                if email_address:
                    db.add(MemberEmail(
                        member_id=member.id,
                        address=email_address,
                        is_primary=(i == 0),
                    ))

        # Phone numbers (semicolon-separated in one cell)
        phones_str = (values.get("phone_numbers") or "").strip()
        if phones_str and not existing:
            for i, phone_number in enumerate(phones_str.split(";")):
                phone_number = phone_number.strip()
                if phone_number:
                    db.add(MemberPhone(
                        member_id=member.id,
                        number=phone_number,
                        is_primary=(i == 0),
                    ))

    await db.commit()

    message = t_for(request, "members.list.csv_import_summary", created=created, updated=updated)
    if errors:
        message += t_for(request, "members.list.csv_import_errors_suffix", count=len(errors))
        # Show the first few error details so the cause is visible right away
        message += " – " + " | ".join(errors[:3])
        if len(errors) > 3:
            message += t_for(request, "members.list.csv_import_more_errors", count=len(errors) - 3)

    import urllib.parse
    return RedirectResponse(
        f"/members/?message={urllib.parse.quote(message)}",
        status_code=302,
    )
