"""Special agreements with the leaseholders of a parcel (issue #568, ADR
0164): kept on the parcel, for all of them together, and ended with the
tenancy. Independent of how (or whether) a lease is signed. Flush only --
the caller commits. Every change goes into the parcel's change history."""
from datetime import date
from typing import Iterable, List, Optional

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ChangeHistory, MemberParcel, ParcelAgreement
from app.services.errors import ServiceError

MAX_LENGTH = 2000
_ERR = "parcels.agreements.errors."


def _describe(agreement: ParcelAgreement) -> str:
    until = f" – {agreement.ended_on:%d.%m.%Y}" if agreement.ended_on else ""
    return f"{agreement.text} ({agreement.valid_from:%d.%m.%Y}{until})"


def _log(db: AsyncSession, agreement: ParcelAgreement, before: Optional[str], user_id: Optional[str]) -> None:
    if before != (after := _describe(agreement)):
        db.add(ChangeHistory(entity_type="Parcel", entity_id=agreement.parcel_id, field_name="agreement",
                             old_value=before, new_value=after, changed_by_id=user_id))


async def agreements_for(db: AsyncSession, parcel_ids: Iterable[str]) -> List[ParcelAgreement]:
    return list((await db.scalars(
        select(ParcelAgreement).where(ParcelAgreement.parcel_id.in_(list(parcel_ids)))
        .order_by(ParcelAgreement.valid_from, ParcelAgreement.created_at)
    )).all())


async def get_agreement(db: AsyncSession, parcel_id: str, agreement_id: str) -> ParcelAgreement:
    agreement = await db.get(ParcelAgreement, agreement_id)
    if agreement is None or agreement.parcel_id != parcel_id:
        raise ServiceError(_ERR + "not_found", http_status=404)
    return agreement


async def save_agreement(
    db: AsyncSession, parcel_id: str, *, text: str, valid_from: Optional[date], ended_on: Optional[date] = None,
    user_id: Optional[str], agreement: Optional[ParcelAgreement] = None,
) -> ParcelAgreement:
    """Adds an agreement, or changes `agreement` (also to end it)."""
    text = "\n".join(text.splitlines()).strip()
    valid_from = valid_from or date.today()
    if not text:
        raise ServiceError(_ERR + "text_missing", http_status=400)
    if len(text) > MAX_LENGTH:
        raise ServiceError(_ERR + "too_long", http_status=400)
    if ended_on and ended_on < valid_from:
        raise ServiceError(_ERR + "ended_before_start", http_status=400)
    before = _describe(agreement) if agreement else None
    if agreement is None:
        agreement = ParcelAgreement(parcel_id=parcel_id)
        db.add(agreement)
    agreement.text, agreement.valid_from, agreement.ended_on = text, valid_from, ended_on
    await db.flush()
    _log(db, agreement, before, user_id)
    return agreement


async def end_agreements(db: AsyncSession, parcel_id: str, day: date, *, user_id: Optional[str] = None) -> None:
    """The leaseholders change on `day`: what was agreed with the old ones
    ends. Agreements that start on that day or later are the new ones'."""
    for agreement in (await db.scalars(select(ParcelAgreement).where(
        ParcelAgreement.parcel_id == parcel_id, ParcelAgreement.valid_from < day,
        or_(ParcelAgreement.ended_on.is_(None), ParcelAgreement.ended_on > day),
    ))).all():
        before = _describe(agreement)
        agreement.ended_on = day
        _log(db, agreement, before, user_id)
    await db.flush()


async def end_agreements_if_vacant(db: AsyncSession, parcel_id: str, on: Optional[date] = None) -> None:
    """Ends them if every tenancy is over by `on` (default: today). Called
    when a tenancy ends and before a new one begins, because a tenancy may
    also run out by its date, without anyone clicking."""
    ends = (await db.scalars(select(MemberParcel.assigned_until).where(MemberParcel.parcel_id == parcel_id))).all()
    if ends and all(end is not None and end <= (on or date.today()) for end in ends):
        await end_agreements(db, parcel_id, max(ends))


async def lease_text(db: AsyncSession, parcel_id: str, handover_date: Optional[date] = None) -> str:
    """What a new lease prints. Before a handover (`handover_date`) only what
    was agreed with the new leaseholders; otherwise all that still applies
    once the latest upcoming tenancy has begun."""
    start = max([date.today(), *(await db.scalars(select(MemberParcel.assigned_from).where(
        MemberParcel.parcel_id == parcel_id, MemberParcel.assigned_from > date.today())))])
    return "\n".join(
        f"{a.text} (– {a.ended_on:%d.%m.%Y})" if a.ended_on else a.text
        for a in await agreements_for(db, [parcel_id])
        if not a.is_former and (a.valid_from >= handover_date if handover_date else
                                a.ended_on is None or a.ended_on > start)
    )
