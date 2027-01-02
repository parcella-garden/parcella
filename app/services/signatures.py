"""Documents for an electronic signature (issue #282, ADR 0149,
docs/module-signatures.md).

Flow: the board sends a SignatureDocument to a member or applicant; the
signing service emails them a prefilled form; its webhook reports the
result; Parcella then files the signed PDF and audit log, sets Email
consent if the document says so, and takes the signer's values back:
empty member fields are filled, differing ones are offered to the board
("Apply" / "Ignore"), and an applicant's values wait for "Assign a parcel".
"""
import asyncio
import logging
import re
import shutil
from dataclasses import dataclass
import unicodedata
import uuid
from decimal import Decimal
from datetime import date, datetime, timezone
from pathlib import Path
from typing import List, Optional, Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.cloud_storage import CloudStorageError, get_cloud_storage_provider
from app.database import AsyncSessionLocal, active_member_filter
from app.models import (
    Applicant, ClubSetting, Member, MemberEmail, MemberParcel, MemberPhone, SignatureAudience,
    Parcel, SignatureDocument, SignatureKind, SignatureRequest, SignatureRequestStatus as S, SignatureSigner,
    SignatureSource, SignerRole, User,
)
from app.module_flags import load_module_flags
from app.parcel_cloud_folders import (
    InvalidCloudPathError, get_active_folder, get_scheduled_folder, sanitize_relative_path,
)
from app.branding import load_branding
from app.i18n import load_current_language, translate
from app.l10n import format_money, format_number, load_current_currency, load_current_region
from app.pdf_chrome import load_org_footer_context
from app.services.errors import ServiceError
from app.services.processes import cloud_folder_for, tick_signed
from app.signatures import fields as F
from app.signatures import markdown as M
from app.signatures.base import SignatureError, SignatureEvent, SignatureProvider
from app.signatures.registry import SIGNATURES, get_signature_provider

logger = logging.getLogger(__name__)

_ERR = "signatures.errors."
CLOUD_FOLDER_SETTING = "signatures_cloud_folder"
# Signed files when no cloud storage is set up: on the persisted uploads
# volume, but never served from /static (private_uploads_blocked in
# app/main.py) -- only through the permission-checked download route.
LOCAL_DIR = Path("app/static/uploads/private/signatures")
# Markdown forms when no cloud storage is set up (uploaded on the form's page).
LOCAL_TEMPLATES_DIR = Path("app/static/uploads/private/signature_templates")
MAX_TEMPLATE_BYTES = 1024 * 1024
MAX_FILE_BYTES = 30 * 1024 * 1024


def _now() -> datetime:
    return datetime.now(timezone.utc)


_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})


def _slug(text: str) -> str:
    """ASCII-only, for cloud file and folder names: German umlauts spelled
    out, other accents dropped ("Einverständniserklärung" -> "einverstaendniserklaerung")."""
    text = unicodedata.normalize("NFKD", (text or "").translate(_UMLAUTS)).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()[:60] or "document"


# -- documents ---------------------------------------------------------------

async def list_documents(db: AsyncSession, *, include_archived: bool = False) -> List[SignatureDocument]:
    query = select(SignatureDocument).order_by(SignatureDocument.name)
    if not include_archived:
        query = query.where(SignatureDocument.archived_at.is_(None))
    return list((await db.scalars(query)).all())


async def documents_for(db: AsyncSession, audience: SignatureAudience) -> List[SignatureDocument]:
    """What can be sent now: a Markdown form only once a version is uploaded;
    leases come from the handover, not from a person's card."""
    return [d for d in await list_documents(db) if d.offered_to(audience) and d.kind == SignatureKind.PERSONAL
            and (d.source == SignatureSource.TEMPLATE or (d.template_id and d.layout))]


async def get_document(db: AsyncSession, document_id: str) -> SignatureDocument:
    document = await db.get(SignatureDocument, document_id)
    if document is None:
        raise ServiceError(_ERR + "document_not_found", http_status=404)
    return document


def clean_field_map(raw: dict, template_fields: List[str]) -> dict:
    """Only the template's own fields, each to a known source (or left out)."""
    return {name: source for name, source in (raw or {}).items()
            if name in template_fields and source in F.SOURCE_KEYS}


async def save_document(
    db: AsyncSession, document: Optional[SignatureDocument], *, provider: str, name: str, template_id: str,
    audience: str, field_map: dict, sets_email_consent: bool,
) -> SignatureDocument:
    name = (name or "").strip()
    if not name:
        raise ServiceError(_ERR + "name_required")
    if not (template_id or "").strip():
        raise ServiceError(_ERR + "template_required")
    try:
        audience_value = SignatureAudience(audience)
    except ValueError:
        raise ServiceError(_ERR + "invalid_audience")
    if document is None:
        document = SignatureDocument(provider=provider)
        db.add(document)
    document.name = name[:200]
    document.template_id = template_id.strip()[:100]
    document.audience = audience_value
    document.field_map = field_map
    document.sets_email_consent = bool(sets_email_consent)
    await db.commit()
    return document


async def save_markdown_document(
    db: AsyncSession, document: Optional[SignatureDocument], *, provider: str, name: str, template_file: str,
    audience: str, board_signs: bool, sets_email_consent: bool, kind: str = "PERSONAL", max_signers: int = 6,
) -> SignatureDocument:
    """A form from a .md file (ADR 0150): personal, or a lease for all
    leaseholders of a plot (`max_signers` slots)."""
    name = (name or "").strip()
    if not name:
        raise ServiceError(_ERR + "name_required")
    try:
        audience_value = SignatureAudience(audience)
    except ValueError:
        raise ServiceError(_ERR + "invalid_audience")
    if document is None:
        document = SignatureDocument(provider=provider, source=SignatureSource.MARKDOWN, field_map={})
        db.add(document)
    elif document.source != SignatureSource.MARKDOWN:
        raise ServiceError(_ERR + "document_not_found", http_status=404)
    document.name, document.template_file, document.audience = name[:200], template_file, audience_value
    try:
        document.kind = SignatureKind(kind)
    except ValueError:
        raise ServiceError(_ERR + "invalid_kind")
    document.max_signers = max(1, min(int(max_signers or 6), 20))
    document.board_signs, document.sets_email_consent = bool(board_signs), bool(sets_email_consent)
    await db.commit()
    return document


async def set_archived(db: AsyncSession, document: SignatureDocument, archived: bool) -> None:
    document.archived_at = _now() if archived else None
    await db.commit()


async def sent_counts(db: AsyncSession) -> dict:
    """How often each document was sent: {document_id: count}."""
    rows = await db.execute(select(SignatureRequest.document_id, func.count()).group_by(SignatureRequest.document_id))
    return dict(rows.all())


async def delete_document(db: AsyncSession, document: SignatureDocument) -> None:
    """The document and every sending of it (kermie, 2026-12-02): their
    records and locally kept files go; files already filed in the cloud
    stay. Signers go by ON DELETE CASCADE; process fields that named the
    document fall back to "ticked by hand" (SET NULL); a late webhook for
    a deleted request is ignored."""
    request_ids = list((await db.scalars(
        select(SignatureRequest.id).where(SignatureRequest.document_id == document.id))).all())
    await db.execute(delete(SignatureRequest).where(SignatureRequest.document_id == document.id))
    await db.delete(document)
    await db.commit()
    for request_id in request_ids:
        shutil.rmtree(LOCAL_DIR / request_id, ignore_errors=True)


# -- sending -------------------------------------------------------------------

def prefill_values(document: SignatureDocument, *, member: Optional[Member] = None,
                   applicant: Optional[Applicant] = None, email: Optional[str] = None) -> dict:
    """The form's prefilled values: every mapped field the subject has data for."""
    values = {}
    for field_name, source in (document.field_map or {}).items():
        value = F.member_value(member, source, email) if member else F.applicant_value(applicant, source)
        if value:
            values[field_name] = value
    return values


async def send_request(
    db: AsyncSession, provider: SignatureProvider, document: SignatureDocument, *, user: Optional[User],
    member: Optional[Member] = None, applicant: Optional[Applicant] = None, email: Optional[str] = None,
    process_field_id: Optional[str] = None, board_emails: Sequence[str] = (),
) -> SignatureRequest:
    audience = SignatureAudience.MEMBER if member else SignatureAudience.APPLICANT
    if not document.offered_to(audience):
        raise ServiceError(_ERR + "document_not_offered")
    if member:
        addresses = [e.address for e in member.email_addresses]
        email = email if email in addresses else F.member_value(member, "email")
        name = member.full_name
    else:
        email = applicant.email
        name = F.applicant_value(applicant, "full_name")
    if not email:
        raise ServiceError(_ERR + "no_email")

    board = []
    if document.source == SignatureSource.MARKDOWN:
        if not document.template_id or not document.layout:
            raise ServiceError(_ERR + "not_uploaded")
        board = await board_signers(db, document, board_emails)

    request = SignatureRequest(
        document=document, member_id=member.id if member else None,
        applicant_id=applicant.id if applicant else None, email=email, board_email=board[0] if board else None,
        status=S.SENT, sent_by_id=user.id if user else None, sent_at=_now(), process_field_id=process_field_id,
    )
    db.add(request)
    await db.flush()
    try:
        if document.source == SignatureSource.MARKDOWN:
            await _send_markdown(db, provider, document, request, name=name, member=member, applicant=applicant,
                                 board=board)
        else:
            request.provider_submission_id = await provider.send(
                document.template_id, email=email, name=name, request_id=request.id,
                values=prefill_values(document, member=member, applicant=applicant, email=email),
            )
    except SignatureError as e:
        copy = request.provider_template_id
        await db.rollback()
        if copy:
            try:
                await provider.archive_template(copy)
            except SignatureError:
                pass
        raise ServiceError(_ERR + "send_failed", http_status=502, reason=str(e))
    await db.commit()
    return request


# -- Markdown forms (issue #282 part 3, ADR 0150) -------------------------------------

async def lease_documents(db: AsyncSession) -> List[SignatureDocument]:
    """Leases that can be sent: written as Markdown, uploaded, not archived."""
    return [d for d in await list_documents(db)
            if d.kind == SignatureKind.LEASE and d.source == SignatureSource.MARKDOWN and d.template_id and d.layout]


async def lease_requests_for_parcel(db: AsyncSession, parcel_id: str) -> List[SignatureRequest]:
    return list((await db.scalars(
        select(SignatureRequest).options(selectinload(SignatureRequest.document), selectinload(SignatureRequest.signers))
        .where(SignatureRequest.parcel_id == parcel_id).order_by(SignatureRequest.sent_at.desc())
    )).all())


def _person_value(key: str, person, email: str) -> Optional[str]:
    if key in ("signature", "date"):
        return None
    return F.member_value(person, key, email) if isinstance(person, Member) else F.applicant_value(person, key)


async def _plot_values(db: AsyncSession, document: SignatureDocument, parcel: Parcel,
                       lease_start: Optional[date], agreements: str, deposit: Optional[Decimal]) -> dict:
    """What a lease prints for M.PLOT_KEYS. A value the form needs but the
    plot doesn't have stops the sending: no contract with a blank."""
    used = {item["key"] for item in document.layout}
    values = {"plot_number": parcel.plot_number}
    if "plot_area" in used:
        if not parcel.area_sqm:
            raise ServiceError(_ERR + "no_plot_area")
        decimals = 0 if parcel.area_sqm % 1 == 0 else 2
        values["plot_area"] = format_number(parcel.area_sqm, await load_current_region(db), decimals)
    if "lease_start" in used:
        if not lease_start:
            raise ServiceError(_ERR + "no_lease_start")
        values["lease_start"] = lease_start.strftime("%d.%m.%Y")
    if "deposit" in used:
        if deposit is None:
            raise ServiceError(_ERR + "no_deposit")
        values["deposit"] = format_money(deposit, await load_current_region(db), await load_current_currency(db))
    if "agreements" in used:
        width = min(item["w"] for item in document.layout if item["key"] == "agreements")
        if len(agreements) > 2000 or not await asyncio.to_thread(M.agreements_fit, agreements, width):
            raise ServiceError(_ERR + "agreements_too_long")
        values["agreements"] = agreements or translate("signatures.lease.no_agreements", await load_current_language(db))
    return values


async def send_lease(
    db: AsyncSession, provider: SignatureProvider, document: SignatureDocument, *, parcel: Parcel,
    people: list, user: Optional[User], board_emails: Sequence[str] = (), lease_start: Optional[date] = None,
    agreements: str = "", deposit: Optional[Decimal] = None,
) -> SignatureRequest:
    """One lease for all leaseholders of a plot (members, or applicants at a
    handover), then the board (leasehold law, ADR 0150): a copy of the
    uploaded master with exactly len(people) leaseholder slots filled, the
    rest blank paper; all leaseholders sign in parallel (order 0), the board
    after them (order 1)."""
    if document.kind != SignatureKind.LEASE or document not in await lease_documents(db):
        raise ServiceError(_ERR + "document_not_offered")
    if not people:
        raise ServiceError(_ERR + "no_leaseholders")
    if len(people) > document.max_signers:
        raise ServiceError(_ERR + "too_many_leaseholders", count=len(people), max=document.max_signers)
    emails = []
    for person in people:
        email = F.member_value(person, "email") if isinstance(person, Member) else person.email
        if not email:
            raise ServiceError(_ERR + "no_email")
        emails.append(email)
    if len({email.lower() for email in emails}) < len(emails):
        raise ServiceError(_ERR + "shared_email")
    agreements = "\n".join(" ".join(line.split()) for line in agreements.splitlines()).strip()
    plot_values = await _plot_values(db, document, parcel, lease_start, agreements, deposit)
    board = await board_signers(db, document, board_emails)
    board_names = await _board_names(db, board)

    request = SignatureRequest(
        document=document, parcel_id=parcel.id, email=emails[0], board_email=board[0] if board else None,
        status=S.SENT,
        sent_by_id=user.id if user else None, sent_at=_now(),
    )
    for position, (person, email) in enumerate(zip(people, emails), start=1):
        member = person if isinstance(person, Member) else None
        request.signers.append(SignatureSigner(
            position=position, role=SignerRole.LEASEHOLDER, email=email, status=S.SENT,
            member_id=member.id if member else None, applicant_id=None if member else person.id,
            name=member.full_name if member else F.applicant_value(person, "full_name"),
        ))
    for address in board:
        request.signers.append(SignatureSigner(position=0, role=SignerRole.BOARD, email=address, status=S.SENT))
    db.add(request)
    await db.flush()

    try:
        request.provider_template_id = await provider.clone_template(
            document.template_id, f"{document.name} · {parcel.plot_number} · {request.id[:8]}")
        fields, values = [], {position: {} for position in range(1, len(people) + 1)}
        labels: dict = {}
        layout = [item for item in document.layout if not item.get("slot")]
        for slot, (person, email) in enumerate(zip(people, emails), start=1):  # unused slots: blank paper
            items = [item for item in document.layout if item.get("slot") == slot]
            known = {key: _person_value(key, person, email) for key in {item["key"] for item in items} - {"label"}}
            layout += await asyncio.to_thread(M.close_gaps, items, known)
        for item in layout:
            slot = item.get("slot")
            role = _board_role(place) if (place := M.board_place(item["key"])) else f"Leaseholder {slot or 1}"
            if item["key"] == "label":
                labels[slot] = labels.get(slot, 0) + 1
                fields.append({"name": f"label {slot}.{labels[slot]}", "role": role, "type": "text", "readonly": True,
                               "label": True, "bold": bool(item.get("bold")), "default_value": item.get("text", ""),
                               **{k: item[k] for k in ("page", "x", "y", "w", "h")}})
                continue
            name = item["key"] if not slot else f"{item['key']} {slot}"
            if any(f["name"] == name for f in fields):
                name = f"{name}.{sum(1 for f in fields if f['name'].startswith(name))}"
            field = {"name": name, "role": role, "type": item["type"], "readonly": item["key"] in M.PLOT_KEYS,
                     **{k: item[k] for k in ("page", "x", "y", "w", "h")}, **_board_name_field(item["key"], board_names)}
            if item["key"] in M.PLOT_KEYS:
                field["default_value"] = plot_values[item["key"]]
                field["multiline"] = item["key"] == "agreements"
            if item["key"] == "phone":
                field["required"] = True  # the club must be able to reach every leaseholder
            fields.append(field)
            if role.startswith("Leaseholder"):
                index = int(role.split(" ")[1])
                if (value := _person_value(item["key"], people[index - 1], emails[index - 1])):
                    values[index][name] = value
        roles = [(f"Leaseholder {k}", 0) for k in range(1, len(people) + 1)] + _board_roles(board)
        await provider.configure_template(request.provider_template_id, roles, fields)
        signers = [{"role": f"Leaseholder {k}", "email": emails[k - 1], "name": request.signers[k - 1].name,
                    "order": 0, "external_id": f"{request.id}#s{k}", "values": values[k]}
                   for k in range(1, len(people) + 1)]
        signers += _board_submitters(request, board)
        request.provider_submission_id = await provider.send_signers(request.provider_template_id, signers)
    except SignatureError as e:
        copy = request.provider_template_id
        await db.rollback()
        if copy:
            try:
                await provider.archive_template(copy)
            except SignatureError:
                pass
        raise ServiceError(_ERR + "send_failed", http_status=502, reason=str(e))
    await db.commit()
    return request

BOARD_EMAIL_SETTING = "board_signing_email"
TEMPLATES_FOLDER_SETTING = "signature_templates_folder"
DEFAULT_TEMPLATES_FOLDER = "Signature templates"
SIGNER_ROLE, BOARD_ROLE = "Signer", "Board"


async def board_signing_emails(db: AsyncSession) -> List[str]:
    """Everyone who may sign for the board: one or more addresses in one setting."""
    value = await db.scalar(select(ClubSetting.value).where(ClubSetting.key == BOARD_EMAIL_SETTING))
    unique = {address.lower(): address for address in re.split(r"[,;\s]+", value or "") if address}
    return list(unique.values())


def board_places(document: SignatureDocument) -> int:
    """How many board members sign the uploaded version (numbered without
    gaps, master_for() checks that)."""
    return max((M.board_place(f["key"]) or 0 for f in document.layout or []), default=0)


async def board_signers(db: AsyncSession, document: SignatureDocument, chosen: Sequence[str]) -> List[str]:
    """The addresses that sign for the board, in the setting's order. Only
    addresses from the setting count: `chosen` comes from a form."""
    places = board_places(document)
    if not places:
        return []
    emails = await board_signing_emails(db)
    if not emails:
        raise ServiceError(_ERR + "no_board_email")
    if len(emails) < places:
        raise ServiceError(_ERR + "too_few_board_emails")
    if len(emails) > places:
        emails = [address for address in emails if address in chosen]
        if len(emails) != places:
            raise ServiceError(_ERR + "choose_board")
    return emails


async def board_choice(db: AsyncSession, documents: List[SignatureDocument]) -> dict:
    """For the send forms: the board's addresses, and {document_id: places}
    for the documents where the sender has to choose among them."""
    emails = await board_signing_emails(db)
    return {"emails": emails,
            "places": {d.id: places for d in documents if 0 < (places := board_places(d)) < len(emails)}}


async def _board_names(db: AsyncSession, board: List[str]) -> List[Optional[str]]:
    """The member behind each address; None unless it's exactly one."""
    names = []
    for address in board:
        members = (await db.scalars(select(Member).where(active_member_filter(), Member.id.in_(
            select(MemberEmail.member_id).where(func.lower(MemberEmail.address) == address.lower()))))).all()
        names.append(members[0].full_name if len(members) == 1 else None)
    return names


def _board_name_field(key: str, names: List[Optional[str]]) -> dict:
    """{{board_name}}: fixed if Parcella knows it, else typed by the signer."""
    if not key.startswith("board_name"):
        return {}
    name = names[M.board_place(key) - 1]
    return {"readonly": True, "default_value": name} if name else {"required": True}


def _board_role(place: int) -> str:
    return BOARD_ROLE if place == 1 else f"{BOARD_ROLE} {place}"


def _board_roles(board: List[str]) -> List[tuple]:
    return [(_board_role(place), 1) for place in range(1, len(board) + 1)]


def _board_submitters(request: SignatureRequest, board: List[str]) -> List[dict]:
    """All asked at the same time, after the others (order 1)."""
    return [{"role": _board_role(place), "email": address, "name": None, "order": 1,
             "external_id": f"{request.id}#board{place if place > 1 else ''}"}
            for place, address in enumerate(board, start=1)]


async def templates_folder(db: AsyncSession) -> str:
    """The folder in the cloud storage that holds the .md forms (any backend)."""
    value = await db.scalar(select(ClubSetting.value).where(ClubSetting.key == TEMPLATES_FOLDER_SETTING))
    try:
        return sanitize_relative_path(value or "")
    except InvalidCloudPathError:
        return DEFAULT_TEMPLATES_FOLDER


async def templates_storage(db: AsyncSession):
    """The cloud storage holding the forms, or None: then they're kept in
    LOCAL_TEMPLATES_DIR. The caller closes it."""
    if not (await load_module_flags(db)).get("cloud_storage"):
        return None
    return await get_cloud_storage_provider(db)


def _is_template_name(name: str) -> bool:
    return bool(name) and name == Path(name).name and not name.startswith(".") and name.lower().endswith(".md")


async def template_files(db: AsyncSession) -> tuple[List[str], Optional[str]]:
    """The .md files in the templates folder, and an error key if the cloud
    couldn't be read."""
    storage = await templates_storage(db)
    if storage is None:
        if not LOCAL_TEMPLATES_DIR.is_dir():
            return [], None
        return sorted(p.name for p in LOCAL_TEMPLATES_DIR.iterdir() if p.is_file() and _is_template_name(p.name)), None
    try:
        entries = await storage.list_files(await templates_folder(db))
    except CloudStorageError:
        return [], _ERR + "templates_unreachable"
    finally:
        await storage.aclose()
    return sorted(e.name for e in entries if not e.is_directory and _is_template_name(e.name)), None


async def read_template(db: AsyncSession, name: str) -> Optional[str]:
    if not _is_template_name(name or ""):
        return None
    storage = await templates_storage(db)
    if storage is None:
        path = LOCAL_TEMPLATES_DIR / name
        return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else None
    try:
        return (await storage.download_file(await templates_folder(db), name)).decode("utf-8", errors="replace")
    except CloudStorageError:
        return None
    finally:
        await storage.aclose()


async def store_template(db: AsyncSession, filename: str, content: bytes) -> str:
    """An uploaded .md form into the templates folder (same name replaces)."""
    name = _slug(Path(filename or "").stem) + ".md"
    if not (filename or "").lower().endswith(".md"):
        raise ServiceError(_ERR + "template_not_markdown")
    if len(content) > MAX_TEMPLATE_BYTES:
        raise ServiceError(_ERR + "template_too_large")
    try:
        content.decode("utf-8")
    except UnicodeDecodeError:
        raise ServiceError(_ERR + "template_not_markdown")
    storage = await templates_storage(db)
    if storage is None:
        LOCAL_TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
        (LOCAL_TEMPLATES_DIR / name).write_bytes(content)
        return name
    folder = await templates_folder(db)
    try:
        await storage.create_folder(folder)
        await storage.upload_file(folder, name, content)
    except CloudStorageError:
        raise ServiceError(_ERR + "templates_unreachable", http_status=502)
    finally:
        await storage.aclose()
    return name


@dataclass
class Master:
    rendered: Optional[M.Rendered]
    problems: List[str]
    needs_upload: bool
    changes: dict


async def master_for(db: AsyncSession, document: SignatureDocument, language: str) -> Master:
    """The document's file rendered now, what's wrong with it, and whether it
    differs from the version last uploaded to the signing service."""
    markdown = await read_template(db, document.template_file or "")
    if markdown is None:
        return Master(None, [translate(_ERR + "template_missing", language)], False, {})
    branding = await load_branding(db)
    logo_path = Path("app" + branding["logo_url"]) if branding["logo_url"] else None
    footer = await load_org_footer_context(db, branding["club_name"])
    rendered = M.render_template(Path(document.template_file).stem, markdown, footer, logo_path, language,
                                 slots=document.max_signers if document.kind == SignatureKind.LEASE else 0)
    problems = list(rendered.problems)
    keys = {f["key"] for f in rendered.layout}
    has_slots = any(f.get("slot") for f in rendered.layout)
    if document.kind == SignatureKind.PERSONAL and has_slots:
        problems.append(translate(_ERR + "slots_in_personal", language))
    if document.kind == SignatureKind.PERSONAL and keys & set(M.PLOT_KEYS):
        problems.append(translate(_ERR + "plot_in_personal", language))
    if document.kind == SignatureKind.LEASE and not has_slots:
        problems.append(translate(_ERR + "no_slots_in_lease", language))
    if document.kind == SignatureKind.LEASE and any(f["key"] == "confirm" and not f["slot"] for f in rendered.layout):
        problems.append(translate(_ERR + "confirm_outside_slots", language))
    if document.board_signs and "board_signature" not in keys:
        problems.append(translate(_ERR + "board_signature_missing", language))
    places = {M.board_place(k) for k in keys if k.startswith("board_signature")}
    dated = {M.board_place(k) for k in keys if k.startswith(("board_date", "board_name"))}
    if document.board_signs and 1 in places and places | dated != set(range(1, len(places) + 1)):
        problems.append(translate(_ERR + "board_places", language))
    if not document.board_signs and places | dated:
        problems.append(translate(_ERR + "board_not_signing", language))
    if "signature" not in keys:
        problems.append(translate(_ERR + "signature_missing", language))
    return Master(rendered, problems, rendered.fingerprint != document.uploaded_fingerprint,
                  M.field_changes(document.layout, rendered.layout))


async def documents_needing_upload(db: AsyncSession, language: str) -> set:
    """Markdown documents whose file no longer matches the uploaded version
    (or that were never uploaded) -- the hint on the Integrations card."""
    needed = set()
    for document in await list_documents(db):
        if document.source != SignatureSource.MARKDOWN:
            continue
        try:
            master = await master_for(db, document, language)
        except Exception:  # noqa: BLE001 -- a broken file mustn't break the page
            logger.exception("Rendering signature document %s failed", document.id)
            needed.add(document.id)
            continue
        if master.needs_upload or master.problems:
            needed.add(document.id)
    return needed


async def confirm_upload(db: AsyncSession, document: SignatureDocument, template_id: str, master: Master) -> None:
    """The admin uploaded this version and picked it: from now on sendings
    copy that template and place the fields where this render put them."""
    if master.rendered is None or master.problems:
        raise ServiceError(_ERR + "master_has_problems")
    document.template_id = template_id.strip()[:100]
    document.layout = master.rendered.layout
    document.uploaded_fingerprint = master.rendered.fingerprint
    await db.commit()


def _signer_value(key: str, member: Optional[Member], applicant: Optional[Applicant], email: str) -> Optional[str]:
    if key in ("signature", "date"):
        return None
    return F.member_value(member, key, email) if member else F.applicant_value(applicant, key)


async def _send_markdown(db: AsyncSession, provider: SignatureProvider, document: SignatureDocument,
                         request: SignatureRequest, *, name: Optional[str], member: Optional[Member],
                         applicant: Optional[Applicant], board: List[str]) -> None:
    """One sending of a Markdown form: copy the uploaded master, give the
    copy its signer (+ the board) and the fields from the stored layout,
    send. The copy is archived when the request ends."""
    board_names = await _board_names(db, board)
    request.provider_template_id = await provider.clone_template(
        document.template_id, f"{document.name} · {request.id[:8]}")
    seen: dict = {}
    fields, values = [], {}
    for item in document.layout:
        if item.get("slot") or item["key"] == "label":
            continue  # leaseholder slots: leases only
        seen[item["key"]] = seen.get(item["key"], 0) + 1
        field_name = item["key"] if seen[item["key"]] == 1 else f"{item['key']} {seen[item['key']]}"
        place = M.board_place(item["key"])
        fields.append({"name": field_name, "role": _board_role(place) if place else SIGNER_ROLE, "type": item["type"],
                       "readonly": item["key"] in M.PLOT_KEYS,
                       **{k: item[k] for k in ("page", "x", "y", "w", "h")}, **_board_name_field(item["key"], board_names)})
        if not place and (value := _signer_value(item["key"], member, applicant, request.email)):
            values[field_name] = value
    roles = [(SIGNER_ROLE, 0)] + _board_roles(board)
    await provider.configure_template(request.provider_template_id, roles, fields)
    signers = [{"role": SIGNER_ROLE, "email": request.email, "name": name, "order": 0,
                "external_id": request.id, "values": values}]
    signers += _board_submitters(request, board)
    request.provider_submission_id = await provider.send_signers(request.provider_template_id, signers)


async def requests_for(db: AsyncSession, *, member_id: Optional[str] = None,
                       applicant_id: Optional[str] = None) -> List[SignatureRequest]:
    query = select(SignatureRequest).options(selectinload(SignatureRequest.document)).order_by(
        SignatureRequest.sent_at.desc()
    )
    if member_id:
        query = query.where(SignatureRequest.member_id == member_id)
    else:
        query = query.where(SignatureRequest.applicant_id == applicant_id)
    return list((await db.scalars(query)).all())


async def requests_for_process_fields(db: AsyncSession, field_ids: List[str]) -> List[SignatureRequest]:
    return list((await db.scalars(
        select(SignatureRequest).where(SignatureRequest.process_field_id.in_(field_ids))
        .order_by(SignatureRequest.sent_at.desc())
    )).all())


async def get_request(db: AsyncSession, request_id: str) -> SignatureRequest:
    request = await db.scalar(
        select(SignatureRequest).options(selectinload(SignatureRequest.document), selectinload(SignatureRequest.signers))
        .where(SignatureRequest.id == request_id)
    )
    if request is None:
        raise ServiceError(_ERR + "request_not_found", http_status=404)
    return request


# -- the webhook -----------------------------------------------------------------

async def _load_member_contacts(db: AsyncSession, member_id: str) -> Optional[Member]:
    """For writing values back during the handover: emails and phones fresh,
    but not the plots -- reloading those would overwrite the plot the
    handover is working on (its tenant list would then lazy-load)."""
    return await db.scalar(
        select(Member).where(Member.id == member_id).options(
            selectinload(Member.email_addresses), selectinload(Member.phone_numbers),
        ).execution_options(populate_existing=True)
    )


async def _load_member(db: AsyncSession, member_id: str) -> Optional[Member]:
    return await db.scalar(
        select(Member).where(Member.id == member_id).options(
            selectinload(Member.email_addresses), selectinload(Member.phone_numbers),
            selectinload(Member.parcel_assignments).selectinload(MemberParcel.parcel),
        ).execution_options(populate_existing=True)
    )


async def _lease_signer(db: AsyncSession, request: SignatureRequest, signer: Optional[str]) -> Optional[SignatureSigner]:
    """The leaseholder behind an event ("s2" = position 2), if it's a lease."""
    if not request.parcel_id or not signer or not signer.startswith("s") or not signer[1:].isdigit():
        return None
    return next((s for s in request.signers if s.role == SignerRole.LEASEHOLDER and s.position == int(signer[1:])), None)


def _source_for(document: SignatureDocument, field_name: str) -> Optional[str]:
    """Which member data a returned field belongs to: the admin's map for a
    hand-built template; for a Markdown form Parcella named the fields after
    their placeholder ("street", "street 2")."""
    if document.source == SignatureSource.TEMPLATE:
        return (document.field_map or {}).get(field_name)
    base = field_name.split(" ")[0]
    return base if base in F.SOURCE_KEYS else None


async def handle_event(db: AsyncSession, event: SignatureEvent) -> tuple[Optional[SignatureRequest], Optional[str]]:
    """Applies a verified webhook event. Returns the request and what to do
    after the response: "file" (fetch and file the signed documents, once)
    or "archive" (drop the per-sending copy), else None. Idempotent: a
    repeated delivery changes nothing."""
    request = None
    options = (selectinload(SignatureRequest.document), selectinload(SignatureRequest.signers))
    if event.request_id:
        request = await db.scalar(
            select(SignatureRequest).options(*options).where(SignatureRequest.id == event.request_id).with_for_update()
            .execution_options(populate_existing=True)  # the status as of the lock, not an earlier read
        )
    if request is None and event.submission_id:
        request = await db.scalar(
            select(SignatureRequest).options(*options)
            .where(SignatureRequest.provider_submission_id == event.submission_id).with_for_update()
            .execution_options(populate_existing=True)
        )
    if request is None or request.status != S.SENT:
        return None, None

    if event.kind in ("declined", "expired"):
        request.status = S.DECLINED if event.kind == "declined" else S.EXPIRED
        signer = await _lease_signer(db, request, event.signer)
        if signer is not None:
            signer.status = request.status
        await db.commit()
        return request, "archive"
    if event.kind == "signed" and (event.signer or "").startswith("board"):
        # The board signs last. "completed" reports the whole too, but only if
        # the admin ticked that event in the service (issue #552).
        if not event.all_signed:
            return None, None
    elif event.kind == "signed" and request.parcel_id:
        signer = await _lease_signer(db, request, event.signer)
        if signer is None or signer.status != S.SENT:
            return None, None  # a repeat
        signer.status, signer.completed_at = S.COMPLETED, _now()
        signer.returned_values = [
            {"field": name, "value": value, "source": source}
            for name, value in event.values.items() if (source := _source_for(request.document, name))
        ]
        if signer.member_id:
            member = await _load_member(db, signer.member_id)
            if member is not None:
                fill_empty_member_fields(db, member, signer)
        await db.flush()
        leaseholders = [s for s in request.signers if s.role == SignerRole.LEASEHOLDER]
        if request.board_email or any(s.status != S.COMPLETED for s in leaseholders):
            await db.commit()
            return None, None  # others still sign; "completed" reports the whole
    elif event.kind == "signed":
        if request.returned_values is None:
            # Only mapped fields: the rest (signature images, the signing date)
            # carries no member data, and image values are expiring links.
            request.returned_values = [
                {"field": name, "value": value, "source": source}
                for name, value in event.values.items() if (source := _source_for(request.document, name))
            ]
            if request.member_id:
                member = await _load_member(db, request.member_id)
                if member is not None:
                    fill_empty_member_fields(db, member, request)
                    if request.document.sets_email_consent:
                        member.email_notifications = True
        if request.board_email:
            await db.commit()
            return None, None  # the board signs after
    elif event.kind != "completed":
        return None, None

    request.status = S.COMPLETED
    request.completed_at = _now()
    await db.commit()
    if request.process_field_id:
        # A checkbox in a process waits for this signature (issue #282 part 2).
        await tick_signed(db, request.process_field_id, f"✓ {request.document.name}")
    return request, "file"


async def check_status(db: AsyncSession, provider: SignatureProvider, request: SignatureRequest) -> Optional[str]:
    """Asks the service where a request stands and applies what a webhook
    should have reported. Returns handle_event's action, None if it's still open."""
    if request.status != S.SENT or not request.provider_submission_id:
        return None
    try:
        events = await provider.submission_events(request.provider_submission_id)
    except SignatureError as e:
        raise ServiceError(_ERR + "check_failed", reason=str(e))
    request_id = request.id
    for event in events:
        event.request_id = request_id  # only ever this request, whatever the service says
        _, action = await handle_event(db, event)
        if action:
            return action
    return None


# -- values back into member data ---------------------------------------------------

def returned_by_source(request: SignatureRequest) -> dict:
    """{source: value} for the mapped, writable, non-empty returned values."""
    result = {}
    for item in request.returned_values or []:
        source, value = item.get("source"), (item.get("value") or "").strip()
        if source in F.WRITABLE and value:
            result[source] = value
    return result


def _current(member: Member, source: str) -> List[str]:
    if source == "email":
        return [e.address for e in member.email_addresses]
    if source == "phone":
        return [p.number for p in member.phone_numbers]
    value = F.member_value(member, source)
    return [value] if value else []


def _write(db: AsyncSession, member: Member, source: str, value: str) -> bool:
    """Writes one returned value into the member's data. Email and phone
    are added (as primary if it's the first one), never replaced."""
    if source == "email":
        db.add(MemberEmail(member_id=member.id, address=value[:255], is_primary=not member.email_addresses))
    elif source == "phone":
        db.add(MemberPhone(member_id=member.id, number=value[:50], is_primary=not member.phone_numbers))
    elif source == "date_of_birth":
        parsed = F.parse_date(value)
        if parsed is None:
            return False
        member.date_of_birth = parsed
    elif source in F.MEMBER_COLUMNS:
        limit = {"postal_code": 10, "city": 100, "first_name": 100, "last_name": 100}.get(source, 255)
        setattr(member, source, value[:limit])
    else:
        return False
    return True


def fill_empty_member_fields(db: AsyncSession, member: Member, request: SignatureRequest) -> None:
    """Fills what the member doesn't have yet; differing values stay for
    the board to decide (differences())."""
    settled = set(request.settled_sources or [])
    for source, value in returned_by_source(request).items():
        current = _current(member, source)
        if not current and _write(db, member, source, value):
            settled.add(source)
        elif any(F.normalized(source, c) == F.normalized(source, value) for c in current):
            settled.add(source)
    request.settled_sources = sorted(settled)


def differences(member: Member, request: SignatureRequest) -> List[dict]:
    """Returned values that differ from the member's data and weren't
    applied or ignored yet."""
    if request.status != S.COMPLETED or request.member_id != member.id:
        return []
    settled = set(request.settled_sources or [])
    result = []
    for source, value in returned_by_source(request).items():
        if source in settled:
            continue
        current = _current(member, source)
        if any(F.normalized(source, c) == F.normalized(source, value) for c in current):
            continue
        result.append({"source": source, "current": ", ".join(current), "returned": value})
    return result


async def settle_difference(db: AsyncSession, member: Member, request: SignatureRequest, source: str,
                            apply: bool) -> None:
    returned = returned_by_source(request)
    if request.member_id != member.id or source not in returned:
        raise ServiceError(_ERR + "difference_not_found", http_status=404)
    if apply and not _write(db, member, source, returned[source]):
        raise ServiceError(_ERR + "invalid_value")
    request.settled_sources = sorted(set(request.settled_sources or []) | {source})
    await db.commit()


# -- applicants becoming members ("Assign a parcel") ------------------------------------

async def takeover_preview(db: AsyncSession, applicant_id: str) -> dict:
    """{source: value} an applicant's signed documents will bring into the
    new member: the latest completed request wins per field."""
    values: dict = {}
    items = await requests_for(db, applicant_id=applicant_id) + await signer_rows_for(db, applicant_id=applicant_id)
    for item in sorted(items, key=_sent_at):  # oldest first
        if item.status == S.COMPLETED:
            values.update(returned_by_source(item))
    return values


def _sent_at(item) -> datetime:
    return item.sent_at if isinstance(item, SignatureRequest) else item.request.sent_at


async def signer_rows_for(db: AsyncSession, *, member_id: Optional[str] = None,
                          applicant_id: Optional[str] = None) -> List[SignatureSigner]:
    """A person's leases: their signer rows, newest first."""
    query = select(SignatureSigner).options(
        selectinload(SignatureSigner.request).selectinload(SignatureRequest.document),
        selectinload(SignatureSigner.request).selectinload(SignatureRequest.parcel),
    ).join(SignatureRequest, SignatureSigner.request_id == SignatureRequest.id).order_by(SignatureRequest.sent_at.desc())
    if member_id:
        query = query.where(SignatureSigner.member_id == member_id)
    else:
        query = query.where(SignatureSigner.applicant_id == applicant_id)
    return list((await db.scalars(query)).all())


async def transfer_to_member(db: AsyncSession, applicant_id: str, member: Member) -> None:
    """Called by the handover (app/services/parcel_handover.py) for each
    applicant that became `member`, before its commit: fills the member's
    empty fields from the signed documents, sets Email consent if one of
    them was a consent form, and moves the requests to the member. A value
    differing from a reused member's data is left as a difference."""
    items = await requests_for(db, applicant_id=applicant_id) + await signer_rows_for(db, applicant_id=applicant_id)
    if not items:
        return
    await db.flush()
    member = await _load_member_contacts(db, member.id) or member
    # Newest first: the latest document fills a field; what an older one
    # says about the same field is superseded, not a difference. A lease
    # signer row moves the same way (the lease itself stays the plot's).
    superseded: set = set()
    for item in sorted(items, key=_sent_at, reverse=True):
        item.member_id, item.applicant_id = member.id, None
        if item.status != S.COMPLETED:
            continue
        fill_empty_member_fields(db, member, item)
        item.settled_sources = sorted(set(item.settled_sources or []) | superseded)
        superseded |= set(returned_by_source(item))
        await db.flush()
        member = await _load_member_contacts(db, member.id) or member
        if item.document.sets_email_consent:
            member.email_notifications = True


# -- filing the signed files ----------------------------------------------------------

async def _target_folder(db: AsyncSession, request: SignatureRequest) -> Optional[str]:
    """The cloud folder for a request's files, or None for local storage:
    the member's plot folder (only current plot), else a subfolder of the
    signatures folder setting -- named after the member, but never after an
    applicant (ADR 0091)."""
    if not (await load_module_flags(db)).get("cloud_storage"):
        return None
    if request.parcel_id:
        # A lease belongs to the new tenancy: the folder scheduled for the
        # new tenants, else the plot's folder -- but not the outgoing
        # tenants' while the signers are still applicants (handover pending).
        folder = await get_scheduled_folder(db, request.parcel_id)
        if folder is None and not any(s.applicant_id for s in request.signers):
            folder = await get_active_folder(db, request.parcel_id)
        if folder is not None:
            try:
                return sanitize_relative_path(folder.relative_path)
            except InvalidCloudPathError:
                pass
    if request.member_id:
        folder = await cloud_folder_for(db, member_id=request.member_id)
        if folder:
            return folder
    base = await db.scalar(select(ClubSetting.value).where(ClubSetting.key == CLOUD_FOLDER_SETTING))
    try:
        base = sanitize_relative_path(base) if (base or "").strip() else None
    except InvalidCloudPathError:
        base = None
    if base is None:
        return None
    if request.parcel_id:
        parcel = await db.get(Parcel, request.parcel_id)
        return f"{base}/plot_{_slug(parcel.plot_number if parcel else 'plot')}"
    if request.member_id:
        member = await db.get(Member, request.member_id)
        return f"{base}/{_slug(member.full_name if member else 'member')}_{request.member_id[:8]}"
    return f"{base}/applicant_{(request.applicant_id or 'x')[:8]}"


def _file_name(request: SignatureRequest, kind: str) -> str:
    day = (request.completed_at or _now()).strftime("%Y%m%d")
    suffix = "" if kind == "document" else "-audit-log"
    return f"{day}-{_slug(request.document.name)}{suffix}-{request.id[:8]}-{uuid.uuid4().hex[:6]}.pdf"


async def file_signed_documents(db: AsyncSession, provider: SignatureProvider, request: SignatureRequest,
                                downloads: List[tuple]) -> None:
    """Downloads the signed PDF(s) and the audit log and files them. A
    failure is recorded on the request (shown to the board); the signed
    original stays in the signing service either way."""
    try:
        if not downloads and request.provider_submission_id:
            # Some events carry no links (e.g. submission.completed): ask for them.
            downloads = await provider.fresh_downloads(request.provider_submission_id)
        if not downloads:
            raise SignatureError("The signing service sent no documents.")
        contents = []
        try:
            for kind, url in downloads:
                contents.append((kind, await provider.download(url)))
        except SignatureError:
            # The webhook's links expire (DocuSeal: 40 minutes); ask for fresh ones.
            if not request.provider_submission_id:
                raise
            contents = [(kind, await provider.download(url))
                        for kind, url in await provider.fresh_downloads(request.provider_submission_id)]
        for kind, content in contents:
            if not content.startswith(b"%PDF") or len(content) > MAX_FILE_BYTES:
                raise SignatureError("A downloaded file isn't a PDF.")

        folder = await _target_folder(db, request)
        storage = await get_cloud_storage_provider(db) if folder else None
        files = []
        if storage is not None:
            try:
                await storage.create_folder(folder)
                for kind, content in contents:
                    name = _file_name(request, kind)
                    await storage.upload_file(folder, name, content)
                    files.append({"kind": kind, "storage": "CLOUD", "folder": folder, "name": name})
            finally:
                await storage.aclose()
        else:
            directory = LOCAL_DIR / request.id
            directory.mkdir(parents=True, exist_ok=True)
            for kind, content in contents:
                name = _file_name(request, kind)
                (directory / name).write_bytes(content)
                files.append({"kind": kind, "storage": "LOCAL", "folder": None, "name": name})
        request.files = files
        request.filing_error = None
    except (SignatureError, CloudStorageError) as e:
        logger.warning("Filing signed documents for request %s failed: %s", request.id, e)
        request.filing_error = str(e)[:300]
    await db.commit()


async def _archive_copy(provider: SignatureProvider, request: SignatureRequest) -> None:
    if request.provider_template_id:
        try:
            await provider.archive_template(request.provider_template_id)
        except SignatureError as e:
            logger.warning("Archiving the copy for request %s failed: %s", request.id, e)


async def file_in_background(request_id: str, downloads: List[tuple]) -> None:
    """For the webhook route's BackgroundTasks: its own session, never raises.
    Files the signed documents, then archives the per-sending copy."""
    try:
        async with AsyncSessionLocal() as db:
            provider = await get_signature_provider(db)
            if provider is None:
                return
            try:
                request = await get_request(db, request_id)
                await file_signed_documents(db, provider, request, downloads)
                await _archive_copy(provider, request)
            finally:
                await provider.aclose()
    except Exception:  # noqa: BLE001 -- a background task must not crash silently
        logger.exception("Filing signed documents for request %s failed", request_id)


async def archive_copy_in_background(request_id: str) -> None:
    """A declined or expired request: drop its per-sending copy."""
    try:
        async with AsyncSessionLocal() as db:
            provider = await get_signature_provider(db)
            if provider is None:
                return
            try:
                await _archive_copy(provider, await get_request(db, request_id))
            finally:
                await provider.aclose()
    except Exception:  # noqa: BLE001
        logger.exception("Archiving the copy for request %s failed", request_id)


async def read_file(db: AsyncSession, request: SignatureRequest, index: int) -> tuple[str, bytes]:
    files = request.files or []
    if not 0 <= index < len(files):
        raise ServiceError(_ERR + "file_not_found", http_status=404)
    entry = files[index]
    if entry["storage"] == "LOCAL":
        base = (LOCAL_DIR / request.id).resolve()
        path = (base / entry["name"]).resolve()
        if base not in path.parents or not path.is_file():
            raise ServiceError(_ERR + "file_not_found", http_status=404)
        return entry["name"], path.read_bytes()
    storage = await get_cloud_storage_provider(db)
    if storage is None:
        raise ServiceError(_ERR + "cloud_not_configured", http_status=502)
    try:
        return entry["name"], await storage.download_file(entry["folder"] or "", entry["name"])
    except CloudStorageError:
        raise ServiceError(_ERR + "cloud_download_failed", http_status=502)
    finally:
        await storage.aclose()


async def is_configured(db: AsyncSession) -> bool:
    provider = await get_signature_provider(db)
    if provider is None:
        return False
    await provider.aclose()
    return True
