"""The deposit of a parcel's leaseholders (issue #570, ADR 0165): worked out
from the club's rates and the parcel's connections, agreed once per tenancy
and then fixed. Ends like the special agreements (ADR 0164, see
end_agreements()). Flush only -- the caller commits."""
from datetime import date
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.l10n import parse_decimal
from app.models import ClubSetting, MemberParcel, MeteringMedium, MeteringPoint, MeteringPointType, ParcelDeposit
from app.module_flags import load_module_flags
from app.services.errors import ServiceError
from app.services.parcel_agreements import describe, log_change

# Setting -> the connection it is for (None: every parcel).
RATES = {"deposit_per_parcel": None, "deposit_water": MeteringMedium.WATER, "deposit_electricity": MeteringMedium.ELECTRICITY}
MAX_AMOUNT = Decimal("99999999")
_ERR = "parcels.deposit.errors."


def valid_amount(raw) -> Optional[Decimal]:
    amount = parse_decimal(raw)
    return amount.quantize(Decimal("0.01")) if amount is not None and 0 <= amount <= MAX_AMOUNT else None


async def calculated_deposit(db: AsyncSession, parcel_id: str) -> Optional[dict]:
    """{"total", "parts": [(rate's setting, amount)]}; None: the club has no
    rates. A connection that is switched off for now still counts."""
    stored = dict((await db.execute(select(ClubSetting.key, ClubSetting.value).where(ClubSetting.key.in_(RATES)))).all())
    rates = {key: amount for key in RATES if (amount := valid_amount(stored.get(key))) is not None}
    if not rates:
        return None
    media = set((await db.scalars(select(MeteringPoint.medium).where(
        MeteringPoint.parcel_id == parcel_id, MeteringPoint.type == MeteringPointType.PARCEL))).all())
    parts = [(key, amount) for key, amount in rates.items() if RATES[key] is None or RATES[key] in media]
    return {"total": sum((amount for _, amount in parts), Decimal("0.00")), "parts": parts}


async def tenancy_start(db: AsyncSession, parcel_id: str) -> date:
    """Since when today's leaseholders' deposit applies. Not simply today: a
    handover takes everything from its date on for the new ones'."""
    starts = (await db.scalars(select(MemberParcel.assigned_from).where(
        MemberParcel.parcel_id == parcel_id,
        or_(MemberParcel.assigned_until.is_(None), MemberParcel.assigned_until > date.today())))).all()
    return min((start for start in starts if start), default=date.today())


async def deposits_for(db: AsyncSession, parcel_id: str) -> List[ParcelDeposit]:
    return list((await db.scalars(
        select(ParcelDeposit).where(ParcelDeposit.parcel_id == parcel_id)
        .order_by(ParcelDeposit.valid_from, ParcelDeposit.created_at)
    )).all())


async def get_deposit(db: AsyncSession, parcel_id: str, deposit_id: str) -> ParcelDeposit:
    deposit = await db.get(ParcelDeposit, deposit_id)
    if deposit is None or deposit.parcel_id != parcel_id:
        raise ServiceError(_ERR + "not_found", http_status=404)
    return deposit


async def save_deposit(
    db: AsyncSession, parcel_id: str, *, amount, valid_from: Optional[date], ended_on: Optional[date] = None,
    user_id: Optional[str], deposit: Optional[ParcelDeposit] = None, handover: bool = False,
) -> ParcelDeposit:
    """Adds a deposit, or changes `deposit`. One per tenancy: only a handover
    may add one while the previous leaseholders' still runs."""
    amount, valid_from = valid_amount(amount), valid_from or await tenancy_start(db, parcel_id)
    if amount is None:
        raise ServiceError(_ERR + "amount_invalid", http_status=400)
    if ended_on and ended_on < valid_from:
        raise ServiceError(_ERR + "ended_before_start", http_status=400)
    if deposit is None and not handover and any(not d.is_former for d in await deposits_for(db, parcel_id)):
        raise ServiceError(_ERR + "exists", http_status=400)
    before = describe(deposit) if deposit else None
    if deposit is None:
        deposit = ParcelDeposit(parcel_id=parcel_id)
        db.add(deposit)
    deposit.amount, deposit.valid_from, deposit.ended_on = amount, valid_from, ended_on
    await db.flush()
    log_change(db, deposit, before, user_id)
    return deposit


async def handover_deposit(db: AsyncSession, parcel_id: str, day: date) -> Optional[ParcelDeposit]:
    """The one already entered for the new leaseholders of a handover on `day`."""
    return next((d for d in reversed(await deposits_for(db, parcel_id)) if not d.is_former and d.valid_from >= day), None)


async def agree_handover_deposit(db: AsyncSession, parcel_id: str, day: date, *, user_id: Optional[str]) -> None:
    """A handover fixes the calculated amount, unless one was entered."""
    if not (await load_module_flags(db))["deposits"]:
        return
    if await handover_deposit(db, parcel_id, day) is None and (calculated := await calculated_deposit(db, parcel_id)):
        await save_deposit(db, parcel_id, amount=calculated["total"], valid_from=day, user_id=user_id, handover=True)


async def lease_deposit(db: AsyncSession, parcel_id: str, handover_date: Optional[date] = None) -> Optional[Decimal]:
    """What a lease prints. Before a handover the entered or calculated
    amount; for an existing tenancy only the agreed one, never a guess."""
    if not (await load_module_flags(db))["deposits"]:
        return None
    if handover_date:
        if deposit := await handover_deposit(db, parcel_id, handover_date):
            return deposit.amount
        calculated = await calculated_deposit(db, parcel_id)
        return calculated["total"] if calculated else None
    start = max([date.today(), *(await db.scalars(select(MemberParcel.assigned_from).where(
        MemberParcel.parcel_id == parcel_id, MemberParcel.assigned_from > date.today())))])
    return next((d.amount for d in reversed(await deposits_for(db, parcel_id))
                 if d.valid_from <= start and (d.ended_on is None or d.ended_on > start)), None)
