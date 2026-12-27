"""
External contacts router (web UI): suppliers, craftsmen, authorities --
companies and the people there (docs/module-external-contacts.md, ADR
0096, ADR 0110). Same shape as the members router, minus everything that
only makes sense for members (parcels, membership dates, email_info).

Business logic lives in app/services/external_contacts.py (ADR 0070).
"""
import base64
import csv
import io
import urllib.parse
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.csv_utils import (
    csv_safe,
    decode_csv_upload,
    guess_column_mapping,
    parse_column_mapping,
    parse_mapped_csv_rows,
    sniff_csv_delimiter,
)
from app.database import active_member_filter, get_db
from app.i18n import AVAILABLE_LANGUAGES, t_for
from app.cloud_storage import CloudStorageError, get_cloud_storage_provider
from app.contact_documents import contact_folder_path, load_base_folder, sanitize_folder_name, upload_filename
from app.contact_filters import ContactListFilter
from app.parcel_cloud_folders import InvalidCloudPathError, sanitize_browse_subpath
from app.models import (
    CONTACT_PERSON_TAG, CustomFieldTarget, ExternalContact, ExternalContactKind, ExternalContactTag, IncomingInvoice,
    Member, PurchaseRequest,
)
from app.module_flags import require_module
from app.paging import page_of, paginate, with_page
from app.permissions import has_permission, require_permission
from app.services import custom_fields as cf
from app.services.errors import ServiceError
from app.services.applicants import load_red_flag_tag, save_red_flag_tag
from app.services.external_contacts import (
    add_email, add_phone, clean_website, count_tag_contacts, create_contact, delete_tag, find_duplicate, get_contact,
    link_member, list_active_contacts, list_tags, merge_companies, merge_phones_and_emails, contact_person_links, picker_groups,
    place_address_on_company, remove_email, remove_phone, rename_tag, resolve_company, set_contact_tags,
    set_tag_translations, soft_delete_contact, tag_contact, unlink_member, untag_contact, update_contact,
)
from app.templating import templates

MODULE = "external_contacts"
CF_TARGET = CustomFieldTarget.EXTERNAL_CONTACT

# Half of the member list's page: every company brings its people along,
# and ticked rows travel in the URL (40 bytes each, nginx allows 8 KB).
# shortcut: over ~195 ticked rows on one page the URL gets too long; send them by POST if that happens
CONTACTS_PER_PAGE = 50

router = APIRouter(
    prefix="/contacts",
    tags=["external-contacts"],
    dependencies=[Depends(require_module(MODULE))],
)


def _with_people():
    """Loader options for a company's people, each with phones, emails
    and tags -- the list and the detail page show them."""
    return selectinload(ExternalContact.people).options(
        selectinload(ExternalContact.phone_numbers),
        selectinload(ExternalContact.email_addresses),
        selectinload(ExternalContact.tags),
    )


async def _get_contact_with_details(db: AsyncSession, contact_id: str) -> Optional[ExternalContact]:
    return await db.scalar(
        select(ExternalContact)
        .options(
            selectinload(ExternalContact.phone_numbers),
            selectinload(ExternalContact.email_addresses),
            selectinload(ExternalContact.tags),
            _with_people(),
        )
        .where(ExternalContact.id == contact_id, ExternalContact.deleted_at.is_(None))
        # The CSV import re-reads a contact it already touched earlier in
        # the same file; without this, its phones/emails would come from
        # the identity map, missing the ones that row just added.
        .execution_options(populate_existing=True)
    )


async def _get_contact_or_404(request: Request, db: AsyncSession, contact_id: str) -> ExternalContact:
    contact = await _get_contact_with_details(db, contact_id)
    if contact is None:
        raise HTTPException(status_code=404, detail=t_for(request, "external_contacts.errors.not_found"))
    return contact


def _redirect_with_error(request: Request, url: str, error: ServiceError) -> RedirectResponse:
    message = t_for(request, error.key, **error.params)
    return RedirectResponse(f"{url}?error={urllib.parse.quote(message)}", status_code=303)


@router.get("/", response_class=HTMLResponse)
async def contacts_list(
    request: Request,
    filters: ContactListFilter = Depends(ContactListFilter.from_query),
    page: int = 1,
    cf_field: str = "",
    db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, MODULE, "read")
    contacts_page = await paginate(db, filters.apply_top_level().options(
        selectinload(ExternalContact.email_addresses),
        selectinload(ExternalContact.phone_numbers),
        selectinload(ExternalContact.tags),
        _with_people(),
    ), page, CONTACTS_PER_PAGE)
    # People that match the search/tag themselves get highlighted under
    # their company, and "Select all" ticks matches only (issue #521).
    matched_ids = set((await db.scalars(filters.apply().with_only_columns(ExternalContact.id))).all())
    return templates.TemplateResponse(request, "external_contacts/list.html", {
        "request": request, "user": user, "contacts": contacts_page.items, "page": contacts_page,
        "matched_ids": matched_ids, "filtered": filters.active,
        "search": filters.search, "tag": filters.tag, "all_tags": await list_tags(db),
        "list_query_string": filters.query_string(),
        # The picked field also without a value yet: the filter then offers its values.
        "cf_field": cf_field[:36], "cf_value": filters.cf_value, **await cf.filter_context(db, CF_TARGET, cf_field[:36]),
    })


# ---------------------------------------------------------------------------
# Create / edit
# ---------------------------------------------------------------------------

async def _form_context(
    request: Request, db: AsyncSession, user, contact, values: Optional[dict] = None, error: str = "",
) -> dict:
    companies = [c for c in await list_active_contacts(db) if c.is_company and c.company_name]
    return {
        "request": request, "user": user, "contact": contact, "all_tags": await list_tags(db),
        "values": values or {}, "fehler": error, "company_names": [c.company_name for c in companies],
        **await cf.form_context(db, CF_TARGET, contact.id if contact else None, await request.form() if error else None),
    }


async def _sync_form_tags(request: Request, db: AsyncSession, contact_id: str) -> Optional[ServiceError]:
    """Returns the error on an invalid new tag name or a tag that can't
    be removed; the rest is saved and the caller sends the user back to
    the form."""
    form = await request.form()
    if form.get("tags_present") != "1":
        return None
    try:
        await set_contact_tags(db, contact_id, tag_ids=form.getlist("tag_ids"), new_names=form.get("new_tags", ""))
    except ServiceError as e:
        await db.commit()
        return e
    return None


@router.get("/new", response_class=HTMLResponse)
async def contact_new_page(request: Request, kind: str = "", company_id: str = "", db: AsyncSession = Depends(get_db)):
    """?kind=PERSON&company_id=… comes from a company's "Add person"."""
    user = await require_permission(request, db, MODULE, "write")
    values = {}
    if kind in (ExternalContactKind.COMPANY.value, ExternalContactKind.PERSON.value):
        values["kind"] = kind
    company = await get_contact(db, company_id) if company_id else None
    if company is not None and company.is_company:
        values.update(kind=ExternalContactKind.PERSON.value, company_name=company.company_name or "")
    return templates.TemplateResponse(
        request, "external_contacts/form.html", await _form_context(request, db, user, None, values),
    )


@router.post("/new")
async def contact_create(
    request: Request,
    kind: str = Form(""),
    company_name: str = Form(""),
    first_name: str = Form(""),
    last_name: str = Form(""),
    position: str = Form(""),
    street: str = Form(""),
    postal_code: str = Form(""),
    city: str = Form(""),
    iban: str = Form(""),
    website: str = Form(""),
    email: str = Form(""),
    phone: str = Form(""),
    notes: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, MODULE, "write")
    if kind not in (ExternalContactKind.COMPANY.value, ExternalContactKind.PERSON.value):
        kind = ""  # inferred from the names, as for the CSV import
    fields = dict(
        kind=kind or None, company_name=company_name, first_name=first_name, last_name=last_name, position=position,
        street=street, postal_code=postal_code, city=city, iban=iban, notes=notes,
        # Hidden for a person: something typed before switching mustn't count.
        website="" if kind == ExternalContactKind.PERSON.value else website,
    )
    form = await request.form()
    try:
        await cf.check_form_values(db, CF_TARGET, form)
        contact = await create_contact(db, **fields)
    except ServiceError as e:
        # Raised before anything was added to the session -- nothing to roll back.
        return templates.TemplateResponse(
            request, "external_contacts/form.html",
            await _form_context(request, db, user, None, {**fields, "kind": kind, "email": email, "phone": phone},
                                t_for(request, e.key, **e.params)),
            status_code=e.http_status,
        )
    if email.strip():
        await add_email(db, contact.id, address=email, is_primary=True)
    if phone.strip():
        await add_phone(db, contact.id, number=phone, is_primary=True)
    await cf.save_form_values(db, CF_TARGET, contact.id, form, user.id)
    if tag_error := await _sync_form_tags(request, db, contact.id):
        return _redirect_with_error(request, f"/contacts/{contact.id}/edit", tag_error)
    await db.commit()
    return RedirectResponse(f"/contacts/{contact.id}", status_code=302)


# ---------------------------------------------------------------------------
# Tags management page -- registered before /{contact_id}.
# ---------------------------------------------------------------------------

async def _get_tag_or_404(db: AsyncSession, tag_id: str) -> ExternalContactTag:
    tag = await db.get(ExternalContactTag, tag_id)
    if tag is None:
        raise HTTPException(status_code=404)
    return tag


@router.get("/tags", response_class=HTMLResponse)
async def tags_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, MODULE, "read")
    return templates.TemplateResponse(request, "external_contacts/tags.html", {
        "request": request, "user": user,
        "tags": await list_tags(db), "contact_counts": await count_tag_contacts(db),
        "languages": AVAILABLE_LANGUAGES, "red_flag_tag": await load_red_flag_tag(db),
    })


@router.post("/tags/red-flag")
async def tag_red_flag(request: Request, tag_id: str = Form(""), db: AsyncSession = Depends(get_db)):
    """Which tag marks contacts whose name/email/phone flags a matching
    applicant (ADR 0098); empty = none."""
    await require_permission(request, db, MODULE, "write")
    try:
        await save_red_flag_tag(db, tag_id.strip() or None)
    except ServiceError as e:
        await db.rollback()
        return _redirect_with_error(request, "/contacts/tags", e)
    await db.commit()
    return RedirectResponse("/contacts/tags", status_code=303)


@router.post("/tags/{tag_id}/rename")
async def tag_rename(tag_id: str, request: Request, name: str = Form(""), db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, MODULE, "write")
    tag = await _get_tag_or_404(db, tag_id)
    try:
        await rename_tag(db, tag, name)
    except ServiceError as e:
        await db.rollback()
        return _redirect_with_error(request, "/contacts/tags", e)
    await db.commit()
    return RedirectResponse("/contacts/tags", status_code=303)


@router.post("/tags/{tag_id}/translations")
async def tag_translations(tag_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, MODULE, "write")
    tag = await _get_tag_or_404(db, tag_id)
    form = await request.form()
    try:
        await set_tag_translations(db, tag, {lang: form.get(f"name_{lang}", "") for lang in AVAILABLE_LANGUAGES})
    except ServiceError as e:
        await db.rollback()
        return _redirect_with_error(request, "/contacts/tags", e)
    await db.commit()
    return RedirectResponse("/contacts/tags", status_code=303)


@router.post("/tags/{tag_id}/delete")
async def tag_delete(tag_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, MODULE, "delete")
    try:
        await delete_tag(db, await _get_tag_or_404(db, tag_id))
    except ServiceError as e:
        return _redirect_with_error(request, "/contacts/tags", e)
    await db.commit()
    return RedirectResponse("/contacts/tags", status_code=303)


# ---------------------------------------------------------------------------
# CSV export / import -- registered before /{contact_id}. Export and
# import use the same columns, so an exported file imports unchanged.
# ---------------------------------------------------------------------------

CSV_IMPORT_PREVIEW_ROWS = 5
CONTACTS_IMPORT_TARGET_FIELDS = [
    "kind", "company_name", "first_name", "last_name", "position", "street", "postal_code", "city",
    "iban", "website", "email_addresses", "phone_numbers", "tags", "notes",
]
CONTACTS_EXPORT_HEADERS = [
    "Typ", "Firma", "Vorname", "Nachname", "Position", "Strasse", "PLZ", "Ort",
    "IBAN", "Webseite", "E-Mail-Adressen", "Telefonnummern", "Tags", "Notizen",
]
# The "Typ" column's values; anything else (or no such column) means:
# a person if the row has a name, a company otherwise.
CSV_KIND_VALUES = {
    "firma": ExternalContactKind.COMPANY, "company": ExternalContactKind.COMPANY,
    "unternehmen": ExternalContactKind.COMPANY, "person": ExternalContactKind.PERSON,
}
CONTACTS_IMPORT_FIELD_ALIASES = {
    "kind": {"typ", "type", "art", "kind"},
    "position": {"position", "funktion", "role", "rolle", "job title"},
    "company_name": {"firma", "company", "company name", "unternehmen", "firmenname"},
    "first_name": {"vorname", "first name", "firstname"},
    "last_name": {"nachname", "last name", "lastname", "surname", "name"},
    "street": {"strasse", "straße", "street", "address", "adresse"},
    "postal_code": {"plz", "postal code", "zip", "zip code", "postcode"},
    "city": {"ort", "city", "town", "stadt"},
    "iban": {"iban"},
    "website": {"webseite", "website", "homepage", "internet", "url"},
    "email_addresses": {"e-mail-adressen", "email addresses", "emails", "e-mail", "email"},
    "phone_numbers": {"telefonnummern", "phone numbers", "phones", "telefon", "phone"},
    "tags": {"tags", "schlagworte", "labels"},
    "notes": {"notizen", "notes", "note", "bemerkung"},
}


def _split_multi(value: Optional[str]) -> list[str]:
    return [part.strip() for part in (value or "").split(";") if part.strip()]


def _uncsv_safe(value: Optional[str]) -> str:
    """Undoes csv_safe()'s leading apostrophe, so a phone number like
    +49... exported by us comes back without it."""
    value = (value or "").strip()
    if len(value) > 1 and value[0] == "'" and value[1] in ("=", "+", "-", "@"):
        return value[1:]
    return value


@router.get("/export/csv")
async def contacts_export_csv(
    request: Request,
    filters: ContactListFilter = Depends(ContactListFilter.from_query),
    ids: List[str] = Query(default=[]),
    all_matching: bool = False,
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, MODULE, "read")
    details = (
        selectinload(ExternalContact.email_addresses),
        selectinload(ExternalContact.phone_numbers),
        selectinload(ExternalContact.tags),
    )
    picked = filters.apply_picked(ids, all_matching)
    if picked is not None:
        # Exactly what was ticked, companies first (sorted before people).
        contacts = (await db.scalars(picked.options(*details))).all()
    else:
        top_level = (await db.scalars(filters.apply_top_level().options(*details, _with_people()))).all()
        # Each company followed by its people -- the list's order, so the
        # file imports back with every company existing before its people.
        contacts = [row for c in top_level for row in [c, *(c.active_people if c.is_company else [])]]

    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    custom_columns = await cf.csv_columns(db, CF_TARGET)
    custom_values = await cf.csv_values(db, CF_TARGET, [c.id for c in contacts])
    writer.writerow(CONTACTS_EXPORT_HEADERS + [csv_safe(header) for _, header in custom_columns])
    for c in contacts:
        writer.writerow([
            "Firma" if c.is_company else "Person",
            csv_safe(c.organisation_name or ""), csv_safe(c.first_name), csv_safe(c.last_name), csv_safe(c.position),
            csv_safe(c.street or ""), csv_safe(c.postal_code or ""), csv_safe(c.city or ""),
            csv_safe(c.iban or ""),
            csv_safe(c.website or ""),
            csv_safe("; ".join(e.address for e in c.email_addresses)),
            csv_safe("; ".join(p.number for p in c.phone_numbers)),
            csv_safe("; ".join(tag.name for tag in c.tags)),
            csv_safe(c.notes or ""),
            *(csv_safe(cf.csv_cell(f, custom_values.get(c.id, {}).get(f.id))) for f, _ in custom_columns),
        ])
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=external-contacts.csv"},
    )


@router.post("/import/preview", response_class=HTMLResponse)
async def contacts_import_preview(request: Request, file: UploadFile = File(...), db: AsyncSession = Depends(get_db)):
    """Step 1 of the column-mapping wizard (ADR 0083), same as members:
    nothing is written yet, the raw CSV round-trips as base64."""
    user = await require_permission(request, db, MODULE, "write")
    content = await file.read()
    text = decode_csv_upload(content)
    delimiter = sniff_csv_delimiter(text)
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    if not rows:
        message = t_for(request, "external_contacts.import.empty_error")
        return RedirectResponse(f"/contacts/?error={urllib.parse.quote(message)}", status_code=303)
    headers = [h.strip() for h in rows[0]]
    custom_targets, custom_labels, custom_aliases = await cf.import_targets(db, CF_TARGET)
    return templates.TemplateResponse(request, "external_contacts/import_preview.html", {
        "request": request, "user": user,
        "headers": headers, "preview_rows": rows[1:1 + CSV_IMPORT_PREVIEW_ROWS],
        "default_mapping": guess_column_mapping(headers, {**CONTACTS_IMPORT_FIELD_ALIASES, **custom_aliases}),
        "target_fields": CONTACTS_IMPORT_TARGET_FIELDS + custom_targets, "custom_labels": custom_labels,
        "csv_content_b64": base64.b64encode(content).decode("ascii"), "delimiter": delimiter,
    })


@router.post("/import/finalize")
async def contacts_import_finalize(
    request: Request,
    csv_content_b64: str = Form(...), delimiter: str = Form(";"),
    db: AsyncSession = Depends(get_db),
):
    """Step 2. A row is a company or a person: the "Typ" column says
    which, without it a row with a name is a person. It matches an
    existing contact the same way duplicates are defined (ignoring
    case): a person by name, a company by company name -- both unique,
    so the match is unambiguous. A person's "Firma" links the company of
    that name, created if needed; the row's address, IBAN and website fill in
    what that company doesn't have yet and stay on the person only if
    they differ. A match gets its fields updated from the non-empty
    cells, and phones, emails and tags it doesn't have yet added;
    nothing is removed. Every field is optional; only completely empty
    rows are skipped."""
    user = await require_permission(request, db, MODULE, "write")
    form = await request.form()
    custom_targets, _, _ = await cf.import_targets(db, CF_TARGET)
    column_mapping = parse_column_mapping(form, CONTACTS_IMPORT_TARGET_FIELDS + custom_targets)
    if not column_mapping:
        message = t_for(request, "external_contacts.import.mapping_required_error")
        return RedirectResponse(f"/contacts/?error={urllib.parse.quote(message)}", status_code=303)
    rows = parse_mapped_csv_rows(csv_content_b64, delimiter, column_mapping)

    created = updated = 0
    errors: list[str] = []
    scalar_fields = ("first_name", "last_name", "position", "street", "postal_code", "city", "iban", "website", "notes")

    for row_number, values in enumerate(rows, start=2):
        values = {k: _uncsv_safe(v) for k, v in values.items()}
        if not any(values.values()):
            continue  # blank line

        try:
            # First: a bad address must skip the row before its company is created.
            values["website"] = clean_website(values.get("website"))
            kind = CSV_KIND_VALUES.get((values.pop("kind", "") or "").lower())
            if kind is None:
                kind = ExternalContactKind.PERSON if values.get("first_name") or values.get("last_name") \
                    else ExternalContactKind.COMPANY
            if kind == ExternalContactKind.COMPANY:
                values.update(first_name="", last_name="", position="")
                existing = await find_duplicate(db, first_name=None, last_name=None, company_name=values.get("company_name"))
            else:
                existing = await find_duplicate(
                    db, first_name=values.get("first_name"), last_name=values.get("last_name"), company_name=None,
                )
                company = await resolve_company(db, values.get("company_name"))
                if company is None and existing is not None:
                    company = existing.company
                if company is not None:
                    values = place_address_on_company(company, values)
            fields = {k: values[k] for k in scalar_fields if values.get(k)}
            if kind == ExternalContactKind.COMPANY or values.get("company_name"):
                fields["company_name"] = values.get("company_name")
            if existing is not None:
                contact = await _get_contact_with_details(db, existing.id)
                await update_contact(db, contact, **{k: v for k, v in fields.items() if v})
                updated += 1
            else:
                contact = await create_contact(db, kind=kind.value, **fields)
                await db.refresh(contact, attribute_names=["phone_numbers", "email_addresses"])
                created += 1
            await merge_phones_and_emails(
                db, contact,
                phones=_split_multi(values.get("phone_numbers")), emails=_split_multi(values.get("email_addresses")),
            )
            for tag_name in _split_multi(values.get("tags")):
                await tag_contact(db, contact.id, name=tag_name)
            # Last: a value that doesn't fit is reported, the rest of the row stays.
            await cf.import_values(db, CF_TARGET, contact.id, cf.import_cells(values), user.id)
        except ServiceError as e:
            errors.append(t_for(request, "external_contacts.import.row_error", row=row_number,
                                error=t_for(request, e.key, **e.params)))

    await db.commit()

    message = t_for(request, "external_contacts.import.summary", created=created, updated=updated)
    if errors:
        message += " " + t_for(request, "external_contacts.import.errors_suffix", count=len(errors))
        message += " – " + " | ".join(errors[:3])
        if len(errors) > 3:
            message += " " + t_for(request, "external_contacts.import.more_errors", count=len(errors) - 3)
    return RedirectResponse(f"/contacts/?message={urllib.parse.quote(message)}", status_code=302)


# ---------------------------------------------------------------------------
# Detail / edit / delete
# ---------------------------------------------------------------------------

@router.get("/{contact_id}", response_class=HTMLResponse)
async def contact_detail(
    contact_id: str,
    request: Request,
    filters: ContactListFilter = Depends(ContactListFilter.from_query),
    docs_path: str = "",
    docs_pick: str = "",
    db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, MODULE, "read")
    contact = await _get_contact_or_404(request, db, contact_id)

    ordered_ids = (await db.scalars(filters.apply_top_level().with_only_columns(ExternalContact.id))).all()
    prev_id = next_id = None
    list_page = 1
    # A person at a company has no row of their own: back to the company's.
    row_id = contact_id if contact_id in ordered_ids else contact.company_id
    if row_id in ordered_ids:
        list_page = page_of(ordered_ids.index(row_id), CONTACTS_PER_PAGE)
    if contact_id in ordered_ids:
        idx = ordered_ids.index(contact_id)
        prev_id = ordered_ids[idx - 1] if idx > 0 else None
        next_id = ordered_ids[idx + 1] if idx < len(ordered_ids) - 1 else None

    # Linked records from other modules -- only if that module is on and
    # the user may read it there anyway.
    # A company's page also lists what's linked to its people.
    flags = getattr(request.state, "module_flags", {})
    permissions = getattr(request.state, "permissions", {})
    linked_ids = [contact_id, *(p.id for p in contact.people)]
    incoming_invoices = None
    if flags.get("finances") and has_permission(permissions, "finances", "read"):
        incoming_invoices = (await db.scalars(
            select(IncomingInvoice)
            .options(
                selectinload(IncomingInvoice.line_items), selectinload(IncomingInvoice.payments),
                selectinload(IncomingInvoice.external_contact),
            )
            .where(IncomingInvoice.external_contact_id.in_(linked_ids))
            .order_by(IncomingInvoice.invoice_date.desc())
        )).all()
    purchase_requests = None
    if flags.get("purchase_requests") and has_permission(permissions, "purchase_requests", "read"):
        purchase_requests = (await db.scalars(
            select(PurchaseRequest)
            .options(selectinload(PurchaseRequest.external_contact))
            .where(PurchaseRequest.external_contact_id.in_(linked_ids))
            .order_by(PurchaseRequest.created_at.desc())
        )).all()

    # Documents belong to the company: a person at one only gets its own
    # card if it still carries a folder of its own (from before ADR 0110).
    documents = None
    if flags.get("cloud_storage") and (contact.company is None or contact.cloud_folder):
        documents = await _documents_context(
            request, db, contact,
            browse_path=sanitize_browse_subpath(docs_path),
            picking=docs_pick == "1" and has_permission(permissions, MODULE, "write"),
        )

    # Members this contact is a contact person for (ADR 0161); None hides the card.
    contact_members = member_choices = None
    if any(tag.system_key == CONTACT_PERSON_TAG for tag in contact.tags) and has_permission(permissions, "members_parcels", "read"):
        contact_members = await contact_person_links(db, contact_id=contact_id)
        linked_member_ids = [link.member_id for link in contact_members]
        member_choices = (await db.scalars(
            select(Member).where(active_member_filter(), Member.id.not_in(linked_member_ids))
            .order_by(Member.last_name, Member.first_name)
        )).all()

    merge_targets = None
    if contact.is_company and has_permission(permissions, MODULE, "delete"):
        merge_targets = [c for c in await list_active_contacts(db) if c.is_company and c.id != contact.id]

    list_query_string = filters.query_string()
    return templates.TemplateResponse(request, "external_contacts/detail.html", {
        "request": request, "user": user, "contact": contact, "all_tags": await list_tags(db),
        "prev_contact_id": prev_id, "next_contact_id": next_id,
        "nav_query_suffix": f"?{list_query_string}" if list_query_string else "",
        "back_query_suffix": with_page(list_query_string, list_page),
        "incoming_invoices": incoming_invoices, "purchase_requests": purchase_requests,
        "documents": documents, "merge_targets": merge_targets,
        "contact_members": contact_members, "member_choices": member_choices,
        "custom_field_rows": await cf.view_rows(db, CF_TARGET, contact.id),
    })


# ---------------------------------------------------------------------------
# Documents in the cloud (ADR 0097): one subfolder of the club-wide base
# folder per contact, picked from the folders that exist there. Only
# with the cloud_storage module on; read lists/downloads, write picks the
# folder and uploads. Deleting files is left to the cloud itself.
# ---------------------------------------------------------------------------

async def _documents_context(
    request: Request, db: AsyncSession, contact: ExternalContact, *, browse_path: str, picking: bool,
) -> dict:
    """Everything the detail page's documents card needs. Cloud errors
    end up in `error` instead of breaking the page."""
    docs = {
        "base_folder": await load_base_folder(db), "browse_path": browse_path, "breadcrumbs": [],
        "files": None, "folder_options": None, "error": None,
    }
    listing = bool(contact.cloud_folder) and not picking
    may_pick = has_permission(getattr(request.state, "permissions", {}), MODULE, "write")
    if not docs["base_folder"] or not (listing or may_pick):
        return docs
    provider = await get_cloud_storage_provider(db)
    if provider is None:
        docs["error"] = t_for(request, "external_contacts.documents.cloud_not_configured")
        return docs
    try:
        if listing:
            docs["breadcrumbs"] = [{"name": contact.cloud_folder, "path": ""}]
            accumulated = []
            for segment in browse_path.split("/") if browse_path else []:
                accumulated.append(segment)
                docs["breadcrumbs"].append({"name": segment, "path": "/".join(accumulated)})
            docs["files"] = await provider.list_files(
                contact_folder_path(docs["base_folder"], contact.cloud_folder, browse_path)
            )
        else:
            entries = await provider.list_files(docs["base_folder"])
            docs["folder_options"] = sorted((e.name for e in entries if e.is_directory), key=str.lower)
    except CloudStorageError as e:
        docs["error"] = str(e)
    finally:
        await provider.aclose()
    return docs


def _documents_redirect(contact_id: str, browse_path: str = "", **params: str) -> RedirectResponse:
    query = {k: v for k, v in params.items() if v}
    if browse_path:
        query["docs_path"] = browse_path
    suffix = f"?{urllib.parse.urlencode(query)}" if query else ""
    return RedirectResponse(f"/contacts/{contact_id}{suffix}#documents", status_code=303)


@router.post("/{contact_id}/documents/folder", dependencies=[Depends(require_module("cloud_storage"))])
async def documents_folder_set(
    contact_id: str, request: Request, folder_name: str = Form(""), db: AsyncSession = Depends(get_db),
):
    """Picks the contact's subfolder ("" unlinks it -- the files stay in
    the cloud)."""
    await require_permission(request, db, MODULE, "write")
    contact = await _get_contact_or_404(request, db, contact_id)
    if folder_name.strip():
        try:
            contact.cloud_folder = sanitize_folder_name(folder_name)
        except InvalidCloudPathError:
            return _documents_redirect(
                contact_id, docs_error=t_for(request, "external_contacts.documents.invalid_folder"),
            )
    else:
        contact.cloud_folder = None
    await db.commit()
    return _documents_redirect(contact_id, docs_saved="1")


async def _documents_folder_or_404(request: Request, db: AsyncSession, contact: ExternalContact) -> str:
    base_folder = await load_base_folder(db)
    if not base_folder or not contact.cloud_folder:
        raise HTTPException(status_code=404, detail=t_for(request, "external_contacts.documents.no_folder"))
    return base_folder


@router.post("/{contact_id}/documents/upload", dependencies=[Depends(require_module("cloud_storage"))])
async def documents_upload(
    contact_id: str, request: Request,
    file: UploadFile = File(...), docs_path: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    """Uploads into the subfolder currently being browsed."""
    await require_permission(request, db, MODULE, "write")
    contact = await _get_contact_or_404(request, db, contact_id)
    base_folder = await _documents_folder_or_404(request, db, contact)
    browse_path = sanitize_browse_subpath(docs_path)
    try:
        filename = upload_filename(file.filename)
    except InvalidCloudPathError:
        return _documents_redirect(
            contact_id, browse_path, docs_error=t_for(request, "external_contacts.documents.invalid_file"),
        )
    provider = await get_cloud_storage_provider(db)
    if provider is None:
        raise HTTPException(status_code=400, detail=t_for(request, "external_contacts.documents.cloud_not_configured"))
    try:
        await provider.upload_file(
            contact_folder_path(base_folder, contact.cloud_folder, browse_path), filename, await file.read(),
        )
    except CloudStorageError as e:
        return _documents_redirect(contact_id, browse_path, docs_error=str(e))
    finally:
        await provider.aclose()
    return _documents_redirect(contact_id, browse_path, docs_uploaded="1")


@router.get("/{contact_id}/documents/download", dependencies=[Depends(require_module("cloud_storage"))])
async def documents_download(
    contact_id: str, request: Request, filename: str, docs_path: str = "",
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, MODULE, "read")
    contact = await _get_contact_or_404(request, db, contact_id)
    base_folder = await _documents_folder_or_404(request, db, contact)
    provider = await get_cloud_storage_provider(db)
    if provider is None:
        raise HTTPException(status_code=400, detail=t_for(request, "external_contacts.documents.cloud_not_configured"))
    try:
        content = await provider.download_file(
            contact_folder_path(base_folder, contact.cloud_folder, sanitize_browse_subpath(docs_path)), filename,
        )
    except CloudStorageError as e:
        raise HTTPException(status_code=502, detail=str(e))
    finally:
        await provider.aclose()
    # The name is percent-encoded, so a CR/LF or quote in a cloud file
    # name can't break out of the header (see CLAUDE.md).
    return Response(
        content=content, media_type="application/octet-stream",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{urllib.parse.quote(filename)}"},
    )


@router.get("/{contact_id}/edit", response_class=HTMLResponse)
async def contact_edit_page(contact_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, MODULE, "write")
    contact = await _get_contact_or_404(request, db, contact_id)
    return templates.TemplateResponse(
        request, "external_contacts/form.html",
        {**await _form_context(request, db, user, contact), "fehler": request.query_params.get("error", "")},
    )


@router.post("/{contact_id}/edit")
async def contact_update(
    contact_id: str,
    request: Request,
    company_name: str = Form(""),
    first_name: str = Form(""),
    last_name: str = Form(""),
    position: str = Form(""),
    street: str = Form(""),
    postal_code: str = Form(""),
    city: str = Form(""),
    iban: str = Form(""),
    website: str = Form(""),
    notes: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, MODULE, "write")
    contact = await _get_contact_or_404(request, db, contact_id)
    fields = dict(
        company_name=company_name, first_name=first_name, last_name=last_name, position=position,
        street=street, postal_code=postal_code, city=city, iban=iban, website=website, notes=notes,
    )
    form = await request.form()
    try:
        await cf.check_form_values(db, CF_TARGET, form)
        await update_contact(db, contact, **fields)
    except ServiceError as e:
        # Raised before any field was changed (update_contact validates
        # first). A rollback here would expire `contact` and make the
        # template lazy-load under asyncio.
        return templates.TemplateResponse(
            request, "external_contacts/form.html",
            await _form_context(request, db, user, contact, fields, t_for(request, e.key, **e.params)),
            status_code=e.http_status,
        )
    await cf.save_form_values(db, CF_TARGET, contact_id, form, user.id)
    if tag_error := await _sync_form_tags(request, db, contact_id):
        return _redirect_with_error(request, f"/contacts/{contact_id}/edit", tag_error)
    await db.commit()
    return RedirectResponse(f"/contacts/{contact_id}", status_code=302)


@router.post("/{contact_id}/delete")
async def contact_delete(contact_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    """Soft delete (ADR 0005): linked incoming invoices and purchase
    requests keep pointing at the contact."""
    await require_permission(request, db, MODULE, "delete")
    contact = await _get_contact_or_404(request, db, contact_id)
    try:
        await soft_delete_contact(db, contact)
    except ServiceError as e:
        return _redirect_with_error(request, f"/contacts/{contact_id}", e)
    await db.commit()
    name = contact.display_name or t_for(request, "external_contacts.unnamed")
    message = t_for(request, "external_contacts.detail.deleted_message", name=name)
    return RedirectResponse(f"/contacts/?message={urllib.parse.quote(message)}", status_code=302)


@router.post("/{contact_id}/merge")
async def contact_merge(contact_id: str, request: Request, target_id: str = Form(""), db: AsyncSession = Depends(get_db)):
    """Folds this company into another one (two spellings of one firm)
    and soft-deletes it -- needs the delete permission, like deleting."""
    await require_permission(request, db, MODULE, "write")
    await require_permission(request, db, MODULE, "delete")
    source = await _get_contact_or_404(request, db, contact_id)
    target = await get_contact(db, target_id.strip())
    if target is None:
        raise HTTPException(status_code=404, detail=t_for(request, "external_contacts.errors.not_found"))
    try:
        await merge_companies(db, source, target)
    except ServiceError as e:
        return _redirect_with_error(request, f"/contacts/{contact_id}", e)
    await db.commit()
    message = t_for(request, "external_contacts.merge.done", source=source.company_name or "–",
                    target=target.company_name or "–")
    return RedirectResponse(f"/contacts/{target.id}?message={urllib.parse.quote(message)}", status_code=303)


# ---------------------------------------------------------------------------
# Tags / phones / emails on one contact
# ---------------------------------------------------------------------------

@router.post("/{contact_id}/tags/add")
async def contact_tag_add(
    contact_id: str, request: Request, name: str = Form(""), db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, MODULE, "write")
    await _get_contact_or_404(request, db, contact_id)
    try:
        await tag_contact(db, contact_id, name=name)
    except ServiceError as e:
        await db.rollback()
        return _redirect_with_error(request, f"/contacts/{contact_id}", e)
    await db.commit()
    return RedirectResponse(f"/contacts/{contact_id}", status_code=303)


@router.post("/{contact_id}/tags/{tag_id}/remove")
async def contact_tag_remove(contact_id: str, tag_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, MODULE, "write")
    try:
        await untag_contact(db, contact_id, tag_id)
    except ServiceError as e:
        return _redirect_with_error(request, f"/contacts/{contact_id}", e)
    await db.commit()
    return RedirectResponse(f"/contacts/{contact_id}", status_code=303)


@router.post("/{contact_id}/members/add")
async def contact_member_add(
    contact_id: str, request: Request, member_id: str = Form(""), remark: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    """Same permissions as on the member page: the link belongs to the member."""
    await require_permission(request, db, MODULE, "read")
    await require_permission(request, db, "members_parcels", "write")
    try:
        await link_member(db, member_id, contact_id, remark)
    except ServiceError as e:
        return _redirect_with_error(request, f"/contacts/{contact_id}", e)
    await db.commit()
    return RedirectResponse(f"/contacts/{contact_id}", status_code=303)


@router.post("/{contact_id}/members/{member_id}/remove")
async def contact_member_remove(contact_id: str, member_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, MODULE, "read")
    await require_permission(request, db, "members_parcels", "write")
    await unlink_member(db, member_id, contact_id)
    await db.commit()
    return RedirectResponse(f"/contacts/{contact_id}", status_code=303)


@router.post("/{contact_id}/phone/add")
async def phone_add(
    contact_id: str, request: Request,
    number: str = Form(...), label: str = Form(""), is_primary: bool = Form(False),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, MODULE, "write")
    await _get_contact_or_404(request, db, contact_id)
    await add_phone(db, contact_id, number=number, label=label, is_primary=is_primary)
    await db.commit()
    return RedirectResponse(f"/contacts/{contact_id}", status_code=302)


@router.post("/{contact_id}/phone/{phone_id}/delete")
async def phone_delete(contact_id: str, phone_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, MODULE, "delete")
    if await remove_phone(db, contact_id, phone_id):
        await db.commit()
    return RedirectResponse(f"/contacts/{contact_id}", status_code=302)


@router.post("/{contact_id}/email/add")
async def email_add(
    contact_id: str, request: Request,
    address: str = Form(...), label: str = Form(""), is_primary: bool = Form(False),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, MODULE, "write")
    await _get_contact_or_404(request, db, contact_id)
    await add_email(db, contact_id, address=address, label=label, is_primary=is_primary)
    await db.commit()
    return RedirectResponse(f"/contacts/{contact_id}", status_code=302)


@router.post("/{contact_id}/email/{email_id}/delete")
async def email_delete(contact_id: str, email_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, MODULE, "delete")
    if await remove_email(db, contact_id, email_id):
        await db.commit()
    return RedirectResponse(f"/contacts/{contact_id}", status_code=302)


# ---------------------------------------------------------------------------
# Contact pickers on other modules' forms (incoming invoices, purchase
# requests -- ADR 0096).
# ---------------------------------------------------------------------------

async def picker_contacts(
    request: Request, db: AsyncSession,
) -> Optional[list[tuple[ExternalContact, list[ExternalContact]]]]:
    """The contacts to offer in a picker, grouped by company
    (picker_groups(), rendered by external_contacts/_picker_options.html),
    or None if this user shouldn't see one (module off, or no read
    access to contacts)."""
    flags = getattr(request.state, "module_flags", {})
    permissions = getattr(request.state, "permissions", {})
    if not flags.get(MODULE) or not has_permission(permissions, MODULE, "read"):
        return None
    return picker_groups(await list_active_contacts(db))


async def resolve_picked_contact(request: Request, db: AsyncSession, contact_id: str) -> Optional[str]:
    """Validates a submitted picker value: "" clears the link, anything
    else must be a non-deleted contact the user may see."""
    if not contact_id.strip():
        return None
    if await picker_contacts(request, db) is None or await get_contact(db, contact_id.strip()) is None:
        raise HTTPException(status_code=400, detail=t_for(request, "external_contacts.errors.not_found"))
    return contact_id.strip()
