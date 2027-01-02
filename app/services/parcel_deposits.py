"""The deposit of a parcel's leaseholders (issue #570, ADR 0165): worked out
from the club's rates and the parcel's connections, agreed once per tenancy
and then fixed. Ends like the special agreements (ADR 0164, see
end_agreements()). The money paid for it: issue #571, ADR 0166. Flush only --
the caller commits."""
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.i18n import load_current_language, translate
from app.l10n import parse_decimal
from app.models import (
    ClubSetting, DepositPayment, DepositPaymentKind, FinanceAccount, Member, MemberParcel, MeteringMedium,
    MeteringPoint, MeteringPointType, Parcel, ParcelDeposit,
)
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


# ---------------------------------------------------------------------------
# The money (ADR 0166)
# ---------------------------------------------------------------------------

@dataclass
class DepositState:
    """A deposit with its payments and its leaseholders."""
    deposit: ParcelDeposit
    plot_number: str
    reference: str  # what the leaseholders are asked to write on the transfer
    members: List[Member] = field(default_factory=list)
    payments: List[DepositPayment] = field(default_factory=list)

    def _sum(self, kind: DepositPaymentKind) -> Decimal:
        return sum((p.amount for p in self.payments if p.kind == kind), Decimal("0.00"))

    @property
    def names(self) -> List[str]:
        return [m.full_name for m in self.members]

    @property
    def received(self) -> Decimal:
        return self._sum(DepositPaymentKind.RECEIVED)

    @property
    def paid_back(self) -> Decimal:
        return self._sum(DepositPaymentKind.PAID_BACK)

    @property
    def kept(self) -> Decimal:
        return self._sum(DepositPaymentKind.KEPT)

    @property
    def held(self) -> Decimal:
        """What the club still owes the leaseholders."""
        return self.received - self.paid_back - self.kept

    @property
    def outstanding(self) -> Decimal:
        return Decimal("0.00") if self.deposit.is_former else max(self.deposit.amount - self.received, Decimal("0.00"))

    @property
    def status(self) -> str:
        if self.outstanding:
            return "partly_paid" if self.received else "unpaid"
        if self.held:
            return "pay_back" if self.deposit.is_former else "held"
        # Ended, but nobody recorded whether it was ever paid: may not just
        # disappear from the list, the club could still owe it.
        began = self.deposit.ended_on is None or self.deposit.ended_on > self.deposit.valid_from
        return "no_payment" if began and self.deposit.amount and not self.received else "settled"

    def mentioned_in(self, text: str) -> bool:
        """The reference as a whole: plot 12 isn't meant by "plot 120"."""
        return bool(re.search(rf"(?<!\w){re.escape(self.reference)}(?!\w)", text or "", re.IGNORECASE))


async def deposit_states(
    db: AsyncSession, *, parcel_id: Optional[str] = None, deposit_id: Optional[str] = None,
) -> List[DepositState]:
    query = select(ParcelDeposit, Parcel.plot_number).join(Parcel, Parcel.id == ParcelDeposit.parcel_id).order_by(
        Parcel.plot_number, ParcelDeposit.valid_from, ParcelDeposit.created_at)
    if parcel_id is not None:
        query = query.where(ParcelDeposit.parcel_id == parcel_id)
    if deposit_id is not None:
        query = query.where(ParcelDeposit.id == deposit_id)
    language = await load_current_language(db)
    states = {d.id: DepositState(d, plot, translate("parcels.deposit.reference", language, plot_number=plot))
              for d, plot in (await db.execute(query)).all()}
    for payment in await db.scalars(select(DepositPayment).where(DepositPayment.deposit_id.in_(list(states)))
                                    .order_by(DepositPayment.paid_on, DepositPayment.created_at)):
        states[payment.deposit_id].payments.append(payment)
    tenancies = (await db.scalars(
        select(MemberParcel).options(selectinload(MemberParcel.member)).join(Member)
        .where(MemberParcel.parcel_id.in_({s.deposit.parcel_id for s in states.values()}))
        .order_by(Member.last_name, Member.first_name)
    )).all()
    for state in states.values():
        state.members = [t.member for t in tenancies if state.deposit.concerns(t)]
    return list(states.values())


async def add_payment(
    db: AsyncSession, deposit_id: str, *, kind: DepositPaymentKind, amount, paid_on: Optional[date],
    note: Optional[str] = None, account_id: Optional[str] = None, user_id: Optional[str],
) -> DepositPayment:
    # Locked, so two refunds at once can't both see the same money.
    if await db.scalar(select(ParcelDeposit.id).where(ParcelDeposit.id == deposit_id).with_for_update()) is None:
        raise ServiceError(_ERR + "not_found", http_status=404)
    amount, note = valid_amount(amount), (note or "").strip()[:255] or None
    if not amount:
        raise ServiceError(_ERR + "amount_invalid", http_status=400)
    if paid_on is None or paid_on > date.today():
        raise ServiceError(_ERR + "date_invalid", http_status=400)
    [state] = await deposit_states(db, deposit_id=deposit_id)
    if kind != DepositPaymentKind.RECEIVED and amount > state.held:
        raise ServiceError(_ERR + "more_than_held", http_status=400)
    if kind == DepositPaymentKind.KEPT:
        account_id = None  # no money moves
        if note is None:
            raise ServiceError(_ERR + "reason_missing", http_status=400)
    if account_id and await db.get(FinanceAccount, account_id) is None:
        raise ServiceError(_ERR + "account_not_found", http_status=400)
    payment = DepositPayment(deposit_id=deposit_id, kind=kind, amount=amount, paid_on=paid_on, note=note,
                             account_id=account_id or None, recorded_by_id=user_id)
    db.add(payment)
    await db.flush()
    return payment


async def delete_payment(db: AsyncSession, deposit_id: str, payment_id: str) -> None:
    """Corrects a mistake. Nothing may have been paid back from it."""
    await db.scalar(select(ParcelDeposit.id).where(ParcelDeposit.id == deposit_id).with_for_update())
    payment = await db.get(DepositPayment, payment_id)
    if payment is None or payment.deposit_id != deposit_id:
        raise ServiceError(_ERR + "payment_not_found", http_status=404)
    [state] = await deposit_states(db, deposit_id=deposit_id)
    if payment.kind == DepositPaymentKind.RECEIVED and payment.amount > state.held:
        raise ServiceError(_ERR + "already_paid_back", http_status=400)
    await db.delete(payment)
    await db.flush()
