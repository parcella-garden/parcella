"""Documents for an electronic signature (issue #282, ADR 0149,
docs/module-signatures.md).

Flow: the board sends a SignatureDocument to a member or applicant; the
signing service emails them a prefilled form; its webhook reports the
result; Parcella then files the signed PDF and audit log, sets Email
consent if the document says so, and takes the signer's values back:
empty member fields are filled, differing ones are offered to the board
("Apply" / "Ignore"), and an applicant's values wait for "Assign a parcel".
"""
import logging
import re
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.cloud_storage import CloudStorageError, get_cloud_storage_provider
from app.database import AsyncSessionLocal
from app.models import (
    Applicant, ClubSetting, Member, MemberEmail, MemberParcel, MemberPhone, SignatureAudience,
    SignatureDocument, SignatureRequest, SignatureRequestStatus as S, User,
)
from app.module_flags import load_module_flags
from app.parcel_cloud_folders import InvalidCloudPathError, sanitize_relative_path
from app.services.errors import ServiceError
from app.services.processes import cloud_folder_for, tick_signed
from app.signatures import fields as F
from app.signatures.base import SignatureError, SignatureEvent, SignatureProvider
from app.signatures.registry import SIGNATURES, get_signature_provider

logger = logging.getLogger(__name__)

_ERR = "signatures.errors."
CLOUD_FOLDER_SETTING = "signatures_cloud_folder"
# Signed files when no cloud storage is set up. Outside app/static, so
# they're only reachable through the permission-checked download route.
LOCAL_DIR = Path("uploads/private/signatures")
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
    return [d for d in await list_documents(db) if d.offered_to(audience)]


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


async def set_archived(db: AsyncSession, document: SignatureDocument, archived: bool) -> None:
    document.archived_at = _now() if archived else None
    await db.commit()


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
    process_field_id: Optional[str] = None,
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

    request = SignatureRequest(
        document=document, member_id=member.id if member else None,
        applicant_id=applicant.id if applicant else None, email=email,
        status=S.SENT, sent_by_id=user.id if user else None, sent_at=_now(), process_field_id=process_field_id,
    )
    db.add(request)
    await db.flush()
    try:
        request.provider_submission_id = await provider.send(
            document.template_id, email=email, name=name, request_id=request.id,
            values=prefill_values(document, member=member, applicant=applicant, email=email),
        )
    except SignatureError as e:
        await db.rollback()
        raise ServiceError(_ERR + "send_failed", http_status=502, reason=str(e))
    await db.commit()
    return request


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
        select(SignatureRequest).options(selectinload(SignatureRequest.document))
        .where(SignatureRequest.id == request_id)
    )
    if request is None:
        raise ServiceError(_ERR + "request_not_found", http_status=404)
    return request


# -- the webhook -----------------------------------------------------------------

async def _load_member(db: AsyncSession, member_id: str) -> Optional[Member]:
    return await db.scalar(
        select(Member).where(Member.id == member_id).options(
            selectinload(Member.email_addresses), selectinload(Member.phone_numbers),
            selectinload(Member.parcel_assignments).selectinload(MemberParcel.parcel),
        ).execution_options(populate_existing=True)
    )


async def handle_event(db: AsyncSession, event: SignatureEvent) -> Optional[SignatureRequest]:
    """Applies a verified webhook event. Returns the request when files
    should be fetched now (first completion), else None. Idempotent: a
    repeated delivery changes nothing."""
    request = None
    if event.request_id:
        request = await db.scalar(
            select(SignatureRequest).options(selectinload(SignatureRequest.document))
            .where(SignatureRequest.id == event.request_id).with_for_update()
        )
    if request is None and event.submission_id:
        request = await db.scalar(
            select(SignatureRequest).options(selectinload(SignatureRequest.document))
            .where(SignatureRequest.provider_submission_id == event.submission_id).with_for_update()
        )
    if request is None or request.status != S.SENT:
        return None

    if event.kind == "declined":
        request.status = S.DECLINED
    elif event.kind == "expired":
        request.status = S.EXPIRED
    elif event.kind == "completed":
        field_map = request.document.field_map or {}
        request.status = S.COMPLETED
        request.completed_at = _now()
        # Only mapped fields: the rest (signature images, the signing date)
        # carries no member data, and image values are expiring links.
        request.returned_values = [
            {"field": name, "value": value, "source": field_map[name]}
            for name, value in event.values.items() if name in field_map
        ]
        if request.member_id:
            member = await _load_member(db, request.member_id)
            if member is not None:
                fill_empty_member_fields(db, member, request)
                if request.document.sets_email_consent:
                    member.email_notifications = True
    await db.commit()
    if event.kind == "completed" and request.process_field_id:
        # A checkbox in a process waits for this signature (issue #282 part 2).
        await tick_signed(db, request.process_field_id, f"✓ {request.document.name}")
    return request if event.kind == "completed" else None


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
    for request in reversed(await requests_for(db, applicant_id=applicant_id)):  # oldest first
        if request.status == S.COMPLETED:
            values.update(returned_by_source(request))
    return values


async def transfer_to_member(db: AsyncSession, applicant_id: str, member: Member) -> None:
    """Called by the handover (app/services/parcel_handover.py) for each
    applicant that became `member`, before its commit: fills the member's
    empty fields from the signed documents, sets Email consent if one of
    them was a consent form, and moves the requests to the member. A value
    differing from a reused member's data is left as a difference."""
    requests = await requests_for(db, applicant_id=applicant_id)  # newest first
    if not requests:
        return
    await db.flush()
    member = await _load_member(db, member.id) or member
    # Newest first: the latest document fills a field; what an older one
    # says about the same field is superseded, not a difference.
    superseded: set = set()
    for request in requests:
        request.member_id, request.applicant_id = member.id, None
        if request.status != S.COMPLETED:
            continue
        fill_empty_member_fields(db, member, request)
        request.settled_sources = sorted(set(request.settled_sources or []) | superseded)
        superseded |= set(returned_by_source(request))
        await db.flush()
        member = await _load_member(db, member.id) or member
        if request.document.sets_email_consent:
            member.email_notifications = True


# -- filing the signed files ----------------------------------------------------------

async def _target_folder(db: AsyncSession, request: SignatureRequest) -> Optional[str]:
    """The cloud folder for a request's files, or None for local storage:
    the member's plot folder (only current plot), else a subfolder of the
    signatures folder setting -- named after the member, but never after an
    applicant (ADR 0091)."""
    if not (await load_module_flags(db)).get("cloud_storage"):
        return None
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


async def file_in_background(request_id: str, downloads: List[tuple]) -> None:
    """For the webhook route's BackgroundTasks: its own session, never raises."""
    try:
        async with AsyncSessionLocal() as db:
            provider = await get_signature_provider(db)
            if provider is None:
                return
            try:
                await file_signed_documents(db, provider, await get_request(db, request_id), downloads)
            finally:
                await provider.aclose()
    except Exception:  # noqa: BLE001 -- a background task must not crash silently
        logger.exception("Filing signed documents for request %s failed", request_id)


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
