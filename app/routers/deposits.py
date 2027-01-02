"""The money for the parcels' deposits (issue #571, ADR 0166): the list of
deposits held, payments, payment request. Needs the finances permission, but
not the finances module -- the agreed amount itself is on the parcel
(app/routers/parcels.py)."""
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deposit_request_pdf import render_deposit_request_pdf
from app.invoice_generation import group_recipients
from app.models import DepositPaymentKind
from app.module_flags import require_module
from app.permissions import require_permission
from app.security_headers import content_disposition
from app.services.errors import ServiceError
from app.services.finances import parse_date_flexible, pdf_context
from app.services.parcel_deposits import DepositState, add_payment, delete_payment, deposit_states
from app.templating import templates

router = APIRouter(prefix="/deposits", tags=["deposits"], dependencies=[Depends(require_module("deposits"))])

STATUSES = ("unpaid", "partly_paid", "held", "pay_back", "no_payment", "settled")


async def _state_or_404(db: AsyncSession, deposit_id: str) -> DepositState:
    states = await deposit_states(db, deposit_id=deposit_id)
    if not states:
        raise HTTPException(status_code=404)
    return states[0]


def _back(state: DepositState, error: str = "") -> RedirectResponse:
    query = f"?deposit_error={error}" if error else ""
    return RedirectResponse(f"/parcels/{state.deposit.parcel_id}{query}#deposit", status_code=303)


@router.get("", response_class=HTMLResponse)
async def deposit_list(request: Request, status: str = "", db: AsyncSession = Depends(get_db)):
    user = await require_permission(request, db, "finances", "read")
    states = await deposit_states(db)
    return templates.TemplateResponse(request, "deposits/list.html", {
        "request": request, "user": user, "statuses": STATUSES, "status": status if status in STATUSES else "",
        # Without a filter everything that still needs someone's attention or money.
        "states": [s for s in states if (s.status == status if status in STATUSES else s.status != "settled")],
        "held": sum((s.held for s in states), Decimal("0.00")),
        "outstanding": sum((s.outstanding for s in states), Decimal("0.00")),
        "pay_back": sum((s.held for s in states if s.status == "pay_back"), Decimal("0.00")),
    })


@router.post("/{deposit_id}/payments")
async def deposit_payment_create(
    deposit_id: str, request: Request, kind: str = Form(...), amount: str = Form(""), paid_on: str = Form(""),
    note: str = Form(""), account_id: str = Form(""), db: AsyncSession = Depends(get_db),
):
    user = await require_permission(request, db, "finances", "write")
    state = await _state_or_404(db, deposit_id)
    if kind not in DepositPaymentKind.__members__:
        raise HTTPException(status_code=422, detail="Invalid kind")
    try:
        await add_payment(db, deposit_id, kind=DepositPaymentKind[kind], amount=amount,
                          paid_on=parse_date_flexible(paid_on), note=note, account_id=account_id, user_id=user.id)
    except ServiceError as e:
        return _back(state, e.key)
    await db.commit()
    return _back(state)


@router.post("/{deposit_id}/payments/{payment_id}/delete")
async def deposit_payment_delete(
    deposit_id: str, payment_id: str, request: Request, db: AsyncSession = Depends(get_db),
):
    await require_permission(request, db, "finances", "delete")
    state = await _state_or_404(db, deposit_id)
    try:
        await delete_payment(db, deposit_id, payment_id)
    except ServiceError as e:
        return _back(state, e.key)
    await db.commit()
    return _back(state)


@router.get("/{deposit_id}/request.pdf")
async def deposit_request(deposit_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    await require_permission(request, db, "finances", "read")
    state = await _state_or_404(db, deposit_id)
    ctx = await pdf_context(db)
    for missing, error in ((not state.outstanding, "nothing_outstanding"), (not state.members, "no_leaseholders"),
                           (not ctx["footer_context"].bank_iban, "no_bank_account")):
        if missing:
            return _back(state, f"parcels.deposit.errors.{error}")
    pdf = render_deposit_request_pdf(
        copies=group_recipients(state.members, ctx["region"]), plot_number=state.plot_number, reference=state.reference,
        agreed=state.deposit.amount, received=state.received, issued=date.today().strftime("%d.%m.%Y"), **ctx,
    )
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": content_disposition(f"{state.reference}.pdf")})
