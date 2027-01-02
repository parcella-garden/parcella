"""Signatures on the member and applicant pages, and the documents an admin
sets up (issue #282, ADR 0149, docs/module-signatures.md).

Nothing here shows up unless the off-by-default `signatures` module is on:
`signature_panel()` returns None then, and the pages render no card. With
the module on but no signing service configured, only system admins see a
hint where to set it up -- never a button that can't work.
"""
import logging
from datetime import date
from typing import List, Optional
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth import require_system_admin
from app.database import get_db
from app.i18n import DEFAULT_LANGUAGE, t_for
from app.models import (
    Applicant, Member, MemberParcel, Parcel, ProcessField, ProcessStage, SignatureAudience, SignatureDocument,
    SignatureRequestStatus, SignatureSigner, SignatureSource, User, UserRole,
)
from app.module_flags import require_module
from app.permissions import require_permission
from app.security_headers import content_disposition
from app.services import processes as process_svc
from app.services.parcel_agreements import lease_text
from app.services.parcel_deposits import lease_deposit
from app.services.parcel_handover import plan_handover
from app.services import signatures as svc
from app.services.errors import ServiceError
from app.signatures import fields as F
from app.signatures.base import SignatureError
from app.signatures.registry import SIGNATURES, get_signature_provider
from app.templating import templates

logger = logging.getLogger(__name__)
_ERR = "signatures.errors."

router = APIRouter(prefix="/signatures", dependencies=[Depends(require_module("signatures"))])
# No module guard here: these pages are system-admin only, and the admin
# check must answer first (tests/test_admin_routes_system_admin_only.py).
admin_router = APIRouter(prefix="/admin/signatures")


def _perm(request: Request, module: str, level: str) -> bool:
    permissions = getattr(request.state, "permissions", {}) or {}
    return bool(permissions.get(module, {}).get(level))


def _is_system_admin(user: Optional[User]) -> bool:
    return bool(user and user.role == UserRole.ADMIN)


async def signature_panel(request: Request, db: AsyncSession, user: Optional[User], *,
                          member: Optional[Member] = None, applicant: Optional[Applicant] = None) -> Optional[dict]:
    """Context for the "Signatures" card, or None when nothing is shown:
    module off, or no read permission, or not configured and not an admin."""
    if not getattr(request.state, "module_flags", {}).get("signatures"):
        return None
    module = "members_parcels" if member else "applicants"
    if not _perm(request, module, "read"):
        return None
    configured = await svc.is_configured(db)
    if not configured and not _is_system_admin(user):
        return None
    audience = SignatureAudience.MEMBER if member else SignatureAudience.APPLICANT
    requests = await svc.requests_for(db, member_id=member.id if member else None,
                                      applicant_id=applicant.id if applicant else None)
    return {
        "configured": configured,
        "can_send": configured and _perm(request, module, "write"),
        "documents": (documents := await svc.documents_for(db, audience) if configured else []),
        "board": await svc.board_choice(db, documents),
        "requests": requests,
        "differences": {r.id: svc.differences(member, r) for r in requests} if member else {},
        # Leases this person signs (issue #282 part 3): their own row of each.
        "leases": (leases := await svc.signer_rows_for(db, member_id=member.id if member else None,
                                                       applicant_id=applicant.id if applicant else None)),
        "lease_differences": {s.id: svc.differences(member, s) for s in leases} if member else {},
        # An applicant's values wait for "Assign a parcel".
        "pending": await svc.takeover_preview(db, applicant.id) if applicant else {},
        "emails": [e.address for e in member.email_addresses] if member else [applicant.email],
        "base": f"/members/{member.id}" if member else f"/applicants/{applicant.id}",
        "sent": request.query_params.get("signature_sent") == "1",
        "still_open": request.query_params.get("signature_open") == "1",
        # Only our own error keys: the query string is user-controlled.
        "error": error if (error := request.query_params.get("signature_error") or "").startswith(_ERR) else None,
    }


def _back(base: str, *, error: Optional[ServiceError] = None, sent: bool = False,
          still_open: bool = False, anchor: str = "signatures") -> RedirectResponse:
    if error is not None:
        if error.params.get("reason"):
            # The service's own words go to the log, not into a URL.
            logger.warning("Signature request failed (%s): %s", error.key, error.params["reason"])
        query = f"signature_error={quote(error.key)}"
    else:
        query = "signature_sent=1" if sent else "signature_open=1" if still_open else "signature_saved=1"
    return RedirectResponse(f"{base}{'&' if '?' in base else '?'}{query}#{anchor}", status_code=303)


async def _send(db: AsyncSession, user: User, base: str, document_id: str, **subject) -> RedirectResponse:
    provider = await get_signature_provider(db)
    if provider is None:
        return _back(base, error=ServiceError("signatures.errors.not_configured"))
    try:
        document = await svc.get_document(db, document_id)
        await svc.send_request(db, provider, document, user=user, **subject)
    except ServiceError as e:
        await db.rollback()
        return _back(base, error=e)
    finally:
        await provider.aclose()
    return _back(base, sent=True)


@router.post("/members/{member_id}/send")
async def send_to_member(member_id: str, request: Request, document_id: str = Form(...),
                         email: str = Form(""), board_emails: List[str] = Form([]),
                         db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, "members_parcels", "write")
    member = await svc._load_member(db, member_id)
    if member is None:
        raise HTTPException(status_code=404, detail=t_for(request, "members.errors.member_not_found"))
    return await _send(db, user, f"/members/{member_id}", document_id, member=member, email=email or None,
                       board_emails=board_emails)


@router.post("/applicants/{applicant_id}/send")
async def send_to_applicant(applicant_id: str, request: Request, document_id: str = Form(...),
                            board_emails: List[str] = Form([]), db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, "applicants", "write")
    applicant = await db.get(Applicant, applicant_id)
    if applicant is None:
        raise HTTPException(status_code=404, detail=t_for(request, "signatures.errors.applicant_not_found"))
    return await _send(db, user, f"/applicants/{applicant_id}", document_id, applicant=applicant,
                       board_emails=board_emails)


async def _request_for(request: Request, db: AsyncSession, request_id: str, level: str):
    try:
        signature_request = await svc.get_request(db, request_id)
    except ServiceError as e:
        raise HTTPException(status_code=404, detail=t_for(request, e.key))
    if signature_request.parcel_id:
        # A lease: the plot's (members') data, plus applicants' while a
        # handover is pending (security review, #282 part 3).
        await require_permission(request, db, "members_parcels", level)
        if any(signer.applicant_id for signer in signature_request.signers):
            await require_permission(request, db, "applicants", level)
    else:
        await require_permission(request, db, "members_parcels" if signature_request.member_id else "applicants", level)
    return signature_request


@router.get("/requests/{request_id}/files/{index}")
async def download(request_id: str, index: int, request: Request, db: AsyncSession = Depends(get_db)):
    signature_request = await _request_for(request, db, request_id, "read")
    try:
        name, content = await svc.read_file(db, signature_request, index)
    except ServiceError as e:
        raise HTTPException(status_code=e.http_status, detail=t_for(request, e.key))
    # The name is generated by Parcella (svc._file_name), never the service's.
    return Response(content, media_type="application/pdf",
                    headers={"Content-Disposition": content_disposition(name)})


@router.post("/requests/{request_id}/check")
async def check_status(request_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    """Asks the signing service now, in case its webhook never arrived."""
    signature_request = await _request_for(request, db, request_id, "write")
    if signature_request.parcel_id:
        base, anchor = f"/parcels/{signature_request.parcel_id}", "lease"
    elif signature_request.member_id:
        base, anchor = f"/members/{signature_request.member_id}", "signatures"
    else:
        base, anchor = f"/applicants/{signature_request.applicant_id}", "signatures"
    provider = await get_signature_provider(db)
    if provider is None:
        return _back(base, error=ServiceError(_ERR + "not_configured"), anchor=anchor)
    try:
        action = await svc.check_status(db, provider, signature_request)
    except ServiceError as e:
        await db.rollback()
        return _back(base, error=e, anchor=anchor)
    finally:
        await provider.aclose()
    # Not a background task: the page that follows should show the files.
    if action == "file":
        await svc.file_in_background(request_id, [])
    elif action == "archive":
        await svc.archive_copy_in_background(request_id)
    return _back(base, still_open=action is None, anchor=anchor)


@router.post("/requests/{request_id}/differences/{source}")
async def settle(request_id: str, source: str, request: Request, action: str = Form(...),
                 db: AsyncSession = Depends(get_db)):
    signature_request = await _request_for(request, db, request_id, "write")
    if not signature_request.member_id or signature_request.status != SignatureRequestStatus.COMPLETED:
        raise HTTPException(status_code=404, detail=t_for(request, "signatures.errors.difference_not_found"))
    member = await svc._load_member(db, signature_request.member_id)
    base = f"/members/{signature_request.member_id}"
    try:
        await svc.settle_difference(db, member, signature_request, source, apply=action == "apply")
    except ServiceError as e:
        await db.rollback()
        return _back(base, error=e)
    return _back(base)


@router.post("/signers/{signer_id}/differences/{source}")
async def settle_signer(signer_id: str, source: str, request: Request, action: str = Form(...),
                        db: AsyncSession = Depends(get_db)):
    """A value a leaseholder entered on a lease that differs from their
    member record: apply or ignore it, as for a personal document."""
    await require_permission(request, db, "members_parcels", "write")
    signer = await db.get(SignatureSigner, signer_id)
    if signer is None or not signer.member_id or signer.status != SignatureRequestStatus.COMPLETED:
        raise HTTPException(status_code=404, detail=t_for(request, "signatures.errors.difference_not_found"))
    member = await svc._load_member(db, signer.member_id)
    base = f"/members/{signer.member_id}"
    try:
        await svc.settle_difference(db, member, signer, source, apply=action == "apply")
    except ServiceError as e:
        await db.rollback()
        return _back(base, error=e)
    return _back(base)


# -- leases: all leaseholders of a plot + the board (issue #282 part 3) ----------------

async def lease_panel(request: Request, db: AsyncSession, parcel_id: str,
                      handover_date: Optional[date] = None) -> Optional[dict]:
    """For the plot page and the handover preview: lease documents and the
    plot's lease requests. None while the module is off or not set up."""
    if not getattr(request.state, "module_flags", {}).get("signatures") or not await svc.is_configured(db):
        return None
    documents = await svc.lease_documents(db)
    # The board's addresses only for those who may send (readers see this card too).
    can_send = _perm(request, "members_parcels", "write")
    return {"documents": documents,
            # Forms that would leave out what was agreed.
            "agreements_unprinted": [d.name for d in documents if not any(f["key"] == "agreements" for f in d.layout)]
            if await lease_text(db, parcel_id, handover_date) else [],
            "board": await svc.board_choice(db, documents if can_send else []),
            "requests": await svc.lease_requests_for_parcel(db, parcel_id),
            "sent": request.query_params.get("signature_sent") == "1",
            "still_open": request.query_params.get("signature_open") == "1",
            "error": error if (error := request.query_params.get("signature_error") or "").startswith(_ERR) else None}


async def _send_lease(db: AsyncSession, user: User, base: str, document_id: str, parcel, people: list,
                      board_emails: List[str], lease_start: Optional[date], handover_date: Optional[date] = None):
    provider = await get_signature_provider(db)
    if provider is None:
        return _back(base, error=ServiceError(_ERR + "not_configured"), anchor="lease")
    try:
        document = await svc.get_document(db, document_id)
        await svc.send_lease(db, provider, document, parcel=parcel, people=people, user=user,
                             board_emails=board_emails, lease_start=lease_start,
                             agreements=await lease_text(db, parcel.id, handover_date),
                             deposit=await lease_deposit(db, parcel.id, handover_date))
    except ServiceError as e:
        await db.rollback()
        return _back(base, error=e, anchor="lease")
    finally:
        await provider.aclose()
    return _back(base, sent=True, anchor="lease")


@router.post("/parcels/{parcel_id}/lease")
async def send_lease_from_plot(parcel_id: str, request: Request, document_id: str = Form(...),
                               board_emails: List[str] = Form([]), db: AsyncSession = Depends(get_db)):
    """To the plot's current and upcoming leaseholders (a change to an
    existing tenancy)."""
    user = await require_permission(request, db, "members_parcels", "write")
    parcel = await db.scalar(select(Parcel).where(Parcel.id == parcel_id).options(
        selectinload(Parcel.member_assignments).selectinload(MemberParcel.member)))
    if parcel is None:
        raise HTTPException(status_code=404, detail="Not found")
    tenancies = [a for a in parcel.member_assignments if not a.is_former]
    people = [await svc._load_member(db, a.member_id) for a in tenancies]
    # One contract, one start: with several dates Parcella can't know which one is meant.
    starts = {a.assigned_from for a in tenancies}
    return await _send_lease(db, user, f"/parcels/{parcel_id}", document_id, parcel, [p for p in people if p],
                             board_emails, starts.pop() if len(starts) == 1 else None)


@router.post("/handover/{applicant_id}/lease")
async def send_lease_from_handover(applicant_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    """Before "Assign a parcel": to the applicant and the co-applicants of
    the planned handover. The plan is worked out again here, so only a
    handover that would be allowed sends anything."""
    user = await require_permission(request, db, "applicants", "write")
    await require_permission(request, db, "members_parcels", "write")
    form = await request.form()
    parcel_id = form.get("parcel_id") or ""
    co_ids = [i for i in form.getlist("co_applicant_ids") if i]
    query = urlencode([("parcel_id", parcel_id), ("handover_date", form.get("handover_date") or "")]
                      + [("co_applicant_ids", i) for i in co_ids])
    base = f"/applicants/{applicant_id}/assign-parcel?{query}"
    try:
        handover_date = date.fromisoformat(form.get("handover_date") or "")
    except ValueError:
        handover_date = date.today()
    try:
        plan = await plan_handover(db, parcel_id=parcel_id, applicant_ids=[applicant_id, *co_ids],
                                   handover_date=handover_date)
    except ServiceError as e:
        return _back(base, error=e, anchor="lease")
    return await _send_lease(db, user, base, form.get("document_id") or "", plan.parcel,
                             [t.applicant for t in plan.incoming], form.getlist("board_emails"), plan.handover_date,
                             plan.handover_date)


# -- processes: a checkbox ticked by a signature (issue #282 part 2) --------------------

async def process_signature_fields(request: Request, db: AsyncSession, user: Optional[User], process) -> dict:
    """For the process page: {field_id: {"document", "request", "can_send"}}
    for checkboxes waiting for a signature -- empty when the module is off
    or not set up, so the page shows plain checkboxes then."""
    if not getattr(request.state, "module_flags", {}).get("signatures"):
        return {}
    fields = [f for s in process.stages for f in s.fields if f.signature_document_id]
    if not fields or not await svc.is_configured(db):
        return {}
    subject_module = "members_parcels" if process.member_id else "applicants" if process.applicant_id else None
    may_send = bool(subject_module) and process.is_open and _perm(request, "processes", "write") \
        and _perm(request, subject_module, "write")
    latest = {}
    for r in await svc.requests_for_process_fields(db, [f.id for f in fields]):
        latest.setdefault(r.process_field_id, r)  # newest first
    result = {}
    for f in fields:
        document = await db.get(SignatureDocument, f.signature_document_id)
        if document is None:
            continue
        audience = SignatureAudience.MEMBER if process.member_id else SignatureAudience.APPLICANT
        result[f.id] = {
            "document": document, "request": latest.get(f.id),
            "board": await svc.board_choice(db, [document]),
            "can_send": may_send and document.offered_to(audience) and not f.value_bool
            and f.stage.position <= process.current_position,
        }
    return result


@router.post("/process-fields/{field_id}/send")
async def send_from_process(field_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    if not getattr(request.state, "module_flags", {}).get("processes", True):
        raise HTTPException(status_code=404, detail="Not found")
    user = await require_permission(request, db, "processes", "write")
    field = await db.get(ProcessField, field_id)
    if field is None or not field.signature_document_id:
        raise HTTPException(status_code=404, detail=t_for(request, "signatures.errors.request_not_found"))
    process = await process_svc.get_process(db, (await db.get(ProcessStage, field.stage_id)).process_id)
    base = f"/processes/{process.id}"
    if not process.is_open or field.stage.position > process.current_position:
        return _back(base, error=ServiceError(_ERR + "document_not_offered"))
    if process.member_id:
        await require_permission(request, db, "members_parcels", "write")
        subject = {"member": await svc._load_member(db, process.member_id)}
    elif process.applicant_id:
        await require_permission(request, db, "applicants", "write")
        subject = {"applicant": await db.get(Applicant, process.applicant_id)}
    else:
        return _back(base, error=ServiceError(_ERR + "no_email"))
    return await _send(db, user, base, field.signature_document_id, process_field_id=field.id,
                       board_emails=(await request.form()).getlist(f"board-{field.id}"), **subject)


# -- admin: the documents ----------------------------------------------------------

async def _template_choices(db: AsyncSession):
    provider = await get_signature_provider(db)
    if provider is None:
        return None, "signatures.errors.not_configured"
    try:
        return await provider.list_templates(), None
    except SignatureError as e:
        return None, str(e)
    finally:
        await provider.aclose()


async def _document_or_404(request: Request, db: AsyncSession, document_id: Optional[str]):
    try:
        return await svc.get_document(db, document_id) if document_id else None
    except ServiceError as e:
        raise HTTPException(status_code=404, detail=t_for(request, e.key))


async def _render_document(request: Request, db: AsyncSession, user: User, document, template_id: Optional[str],
                           error: Optional[str] = None, status_code: int = 200):
    templates_list, list_error = await _template_choices(db)
    chosen = template_id or (document.template_id if document else None)
    template = next((t for t in templates_list or [] if t.id == str(chosen)), None) if chosen else None
    return templates.TemplateResponse(request, "admin/signature_document.html", {
        "request": request, "user": user, "document": document, "templates": templates_list or [],
        "template": template, "error": error or list_error,
        "sources": F.SOURCE_KEYS, "audiences": [a.value for a in SignatureAudience],
    }, status_code=status_code)


# Decorators register bottom-up: "/new" must be registered before "/{document_id}".
@admin_router.get("/documents/{document_id}", response_class=HTMLResponse)
@admin_router.get("/documents/new", response_class=HTMLResponse)
async def document_edit(request: Request, document_id: Optional[str] = None, template_id: Optional[str] = None,
                        db: AsyncSession = Depends(get_db)):
    user = await require_system_admin(request, db)
    document = await _document_or_404(request, db, document_id)
    if (document and document.source == SignatureSource.MARKDOWN) or (
            document is None and request.query_params.get("source") == "MARKDOWN"):
        return await _render_markdown_document(request, db, user, document)
    return await _render_document(request, db, user, document, template_id)


# -- admin: documents written as Markdown (issue #282 part 3, ADR 0150) -----------------

def _language(request: Request) -> str:
    return getattr(request.state, "language", DEFAULT_LANGUAGE)


async def _render_markdown_document(request: Request, db: AsyncSession, user: User, document,
                                    error: Optional[str] = None, status_code: int = 200):
    master = await svc.master_for(db, document, _language(request)) if document else None
    templates_list = None
    if document and master and master.rendered and not master.problems and master.needs_upload:
        templates_list, list_error = await _template_choices(db)
        error = error or list_error
    files, files_error = await svc.template_files(db)
    # Just uploaded: preselected, but not saved yet.
    uploaded = request.query_params.get("file")
    storage = await svc.templates_storage(db)
    if storage is not None:
        await storage.aclose()
    return templates.TemplateResponse(request, "admin/signature_markdown.html", {
        "request": request, "user": user, "document": document, "master": master,
        "files": files, "selected_file": uploaded if uploaded in files else document.template_file if document else None,
        "files_error": files_error, "folder": await svc.templates_folder(db),
        "cloud": storage is not None,
        "audiences": [a.value for a in SignatureAudience], "templates": templates_list or [],
        "board_emails": await svc.board_signing_emails(db), "error": error,
        "saved": request.query_params.get("saved") == "1",
    }, status_code=status_code)


@admin_router.post("/documents/markdown/save")
async def markdown_document_save(request: Request, db: AsyncSession = Depends(get_db)):
    user = await require_system_admin(request, db)
    form = await request.form()
    document = await _document_or_404(request, db, form.get("document_id") or None)
    template_file = form.get("template_file") or None
    if template_file not in (await svc.template_files(db))[0]:
        return await _render_markdown_document(request, db, user, document, error=_ERR + "template_missing",
                                               status_code=400)
    try:
        document = await svc.save_markdown_document(
            db, document, provider=await SIGNATURES.get_active_type(db) or "docuseal",
            name=form.get("name") or "", template_file=template_file, audience=form.get("audience") or "BOTH",
            board_signs=bool(form.get("board_signs")), sets_email_consent=bool(form.get("sets_email_consent")),
            kind=form.get("kind") or "PERSONAL",
            max_signers=int(form.get("max_signers")) if (form.get("max_signers") or "").isdigit() else 6,
        )
    except ServiceError as e:
        await db.rollback()
        return await _render_markdown_document(request, db, user, document, error=e.key, status_code=400)
    return RedirectResponse(f"/admin/signatures/documents/{document.id}?saved=1", status_code=303)


@admin_router.post("/templates/upload")
async def markdown_template_upload(request: Request, document_id: str = Form(""), file: UploadFile = File(...),
                                   db: AsyncSession = Depends(get_db)):
    """A .md form into the templates folder: the cloud's, else Parcella's own."""
    user = await require_system_admin(request, db)
    document = await _document_or_404(request, db, document_id or None)
    try:
        name = await svc.store_template(db, file.filename or "", await file.read(svc.MAX_TEMPLATE_BYTES + 1))
    except ServiceError as e:
        return await _render_markdown_document(request, db, user, document, error=e.key, status_code=400)
    target = f"/admin/signatures/documents/{document.id}?" if document else "/admin/signatures/documents/new?source=MARKDOWN&"
    return RedirectResponse(f"{target}file={quote(name)}", status_code=303)


@admin_router.get("/documents/{document_id}/master.pdf")
async def markdown_master_pdf(document_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    """The PDF to upload to the signing service. Its fingerprint is in the
    file name, so the confirmation can check it's still the same version."""
    await require_system_admin(request, db)
    document = await _document_or_404(request, db, document_id)
    if document is None or document.source != SignatureSource.MARKDOWN:
        raise HTTPException(status_code=404, detail="Not found")
    master = await svc.master_for(db, document, _language(request))
    if master.rendered is None or master.problems:
        raise HTTPException(status_code=409, detail=t_for(request, _ERR + "master_has_problems"))
    name = f"{svc._slug(document.name)}-{master.rendered.fingerprint[:8]}.pdf"
    return Response(master.rendered.pdf, media_type="application/pdf",
                    headers={"Content-Disposition": content_disposition(name)})


@admin_router.post("/documents/{document_id}/uploaded")
async def markdown_uploaded(document_id: str, request: Request, template_id: str = Form(...),
                            fingerprint: str = Form(...), db: AsyncSession = Depends(get_db)):
    user = await require_system_admin(request, db)
    document = await _document_or_404(request, db, document_id)
    if document is None or document.source != SignatureSource.MARKDOWN:
        raise HTTPException(status_code=404, detail="Not found")
    master = await svc.master_for(db, document, _language(request))
    if master.rendered is None or not master.rendered.fingerprint.startswith(fingerprint.strip()[:8] or "-"):
        # The note changed after the PDF was downloaded: that PDF and today's
        # layout wouldn't match.
        return await _render_markdown_document(request, db, user, document, error=_ERR + "master_changed",
                                               status_code=409)
    try:
        await svc.confirm_upload(db, document, template_id, master)
    except ServiceError as e:
        await db.rollback()
        return await _render_markdown_document(request, db, user, document, error=e.key, status_code=400)
    return RedirectResponse(f"/admin/signatures/documents/{document.id}?saved=1", status_code=303)


@admin_router.post("/documents/save")
async def document_save(request: Request, db: AsyncSession = Depends(get_db)):
    user = await require_system_admin(request, db)
    form = await request.form()
    document = await _document_or_404(request, db, form.get("document_id") or None)
    template_id = (form.get("template_id") or "").strip()
    provider = await get_signature_provider(db)
    if provider is None:
        return await _render_document(request, db, user, document, template_id, status_code=400)
    try:
        template = await provider.get_template(template_id)
    except SignatureError as e:
        return await _render_document(request, db, user, document, template_id, error=str(e), status_code=400)
    finally:
        await provider.aclose()
    raw_map = {name: form.get(f"map_{i}") for i, name in enumerate(template.fields)}
    try:
        await svc.save_document(
            db, document, provider=await SIGNATURES.get_active_type(db),
            name=form.get("name") or template.name, template_id=template.id,
            audience=form.get("audience") or "BOTH", field_map=svc.clean_field_map(raw_map, template.fields),
            sets_email_consent=bool(form.get("sets_email_consent")),
        )
    except ServiceError as e:
        await db.rollback()
        return await _render_document(request, db, user, document, template_id, error=e.key, status_code=400)
    return RedirectResponse("/admin/integrations?signatures_saved=1#signatures", status_code=303)


@admin_router.post("/documents/{document_id}/delete")
async def document_delete(document_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_system_admin(request, db)
    await svc.delete_document(db, await _document_or_404(request, db, document_id))
    return RedirectResponse("/admin/integrations?signatures_saved=1#signatures", status_code=303)


@admin_router.post("/documents/{document_id}/archive")
async def document_archive(document_id: str, request: Request, archived: str = Form("1"),
                           db: AsyncSession = Depends(get_db)):
    await require_system_admin(request, db)
    document = await _document_or_404(request, db, document_id)
    await svc.set_archived(db, document, archived == "1")
    return RedirectResponse("/admin/integrations?signatures_saved=1#signatures", status_code=303)
