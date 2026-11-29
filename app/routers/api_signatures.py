"""Signatures REST API and the signing service's webhook (issue #282, ADR 0149).

The webhook is Parcella's first inbound one: public by nature (the signing
service calls it), so it is behind the off-by-default `signatures` module,
rate-limited, and only acts on a request whose signature verifies with the
configured webhook secret. It answers fast; downloading and filing the
signed files runs after the response (BackgroundTasks).
"""
import json
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_auth import require_api_permission
from app.database import get_db
from app.module_flags import require_module
from app.rate_limit import check_and_record, client_ip_key
from app.routers.api_provider_settings import create_provider_settings_router
from app.schemas import SignatureDocumentOut, SignatureRequestOut
from app.services import signatures as svc
from app.signatures.base import SignatureError
from app.signatures.registry import SIGNATURES, get_signature_provider

router = APIRouter(prefix="/api/v1/signatures", tags=["API: Signatures"],
                   dependencies=[Depends(require_module("signatures"))])

settings_router = create_provider_settings_router(
    SIGNATURES, prefix="/api/v1/signatures", tag="API: Signatures", types_path="providers", errors=(SignatureError,),
)

# A signing service sends a handful of events per document; this only
# stops someone hammering the endpoint with forged requests.
_WEBHOOK_MAX_REQUESTS = 120
_WEBHOOK_WINDOW_SECONDS = 60
_MAX_BODY_BYTES = 2 * 1024 * 1024


@router.post("/webhook/{provider_type}", include_in_schema=False)
async def webhook(provider_type: str, request: Request, background_tasks: BackgroundTasks,
                  db: AsyncSession = Depends(get_db)):
    if not check_and_record(client_ip_key(request, "signature-webhook"), _WEBHOOK_MAX_REQUESTS,
                            _WEBHOOK_WINDOW_SECONDS):
        raise HTTPException(status_code=429, detail="Too many requests")
    # Refuse an oversized body before reading it into memory.
    if int(request.headers.get("content-length") or 0) > _MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="Too large")
    if provider_type != await SIGNATURES.get_active_type(db):
        raise HTTPException(status_code=404, detail="Not found")
    provider = await get_signature_provider(db)
    if provider is None:
        raise HTTPException(status_code=404, detail="Not found")
    try:
        body = await request.body()
        if len(body) > _MAX_BODY_BYTES or not provider.verify_webhook(request.headers, body):
            # Same answer for "wrong secret" and "too old": nothing to learn.
            raise HTTPException(status_code=401, detail="Invalid signature")
        try:
            payload = json.loads(body)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid JSON")
        event = provider.parse_webhook(payload) if isinstance(payload, dict) else None
    finally:
        await provider.aclose()

    # Unknown events and unknown requests are acknowledged, so the service
    # doesn't keep retrying something Parcella will never act on.
    if event is not None:
        request_done, action = await svc.handle_event(db, event)
        if action == "file":
            background_tasks.add_task(svc.file_in_background, request_done.id, event.downloads)
        elif action == "archive":
            background_tasks.add_task(svc.archive_copy_in_background, request_done.id)
    return {"ok": True}


@router.get("/documents", response_model=List[SignatureDocumentOut])
async def list_documents(include_archived: bool = False, db: AsyncSession = Depends(get_db),
                         user=Depends(require_api_permission("members_parcels", "read"))):
    return await svc.list_documents(db, include_archived=include_archived)


@router.get("/requests", response_model=List[SignatureRequestOut])
async def list_requests(request: Request, member_id: Optional[str] = None, applicant_id: Optional[str] = None,
                        db: AsyncSession = Depends(get_db),
                        user=Depends(require_api_permission("members_parcels", "read"))):
    """A member's or an applicant's signature requests (newest first). An
    applicant's additionally need read access to applicants."""
    if bool(member_id) == bool(applicant_id):
        raise HTTPException(status_code=422, detail="Pass exactly one of member_id or applicant_id")
    if applicant_id:
        await require_api_permission("applicants", "read")(request, user, db)
    return await svc.requests_for(db, member_id=member_id, applicant_id=applicant_id)
