"""
Parcel inspections (issue #469, docs/module-inspections.md, ADR 0154).
Shared by the HTML router (app/routers/inspections.py) and the REST API
(app/routers/api_inspections.py). Callers commit.

The checklist is custom fields with target INSPECTION (app/services/
custom_fields.py does definitions, validation and storage); this module
adds rounds, the overall rating and the comparison with the plot's
previous inspection.
"""
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    CustomField, CustomFieldKind, CustomFieldTarget, Inspection, InspectionRating, InspectionRound, Parcel,
    ParcelStatus,
)
from app.services import custom_fields as cf
from app.services.custom_fields import RATINGS
from app.services.errors import ServiceError

TARGET = CustomFieldTarget.INSPECTION
NAME_MAX = 200
INSPECTORS_MAX = 300
NOTES_MAX = 20000


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def worst_rating(values) -> Optional[str]:
    """The worst of the given RED/YELLOW/GREEN values (others ignored), or None."""
    found = [v for v in values if v in RATINGS]
    return min(found, key=RATINGS.index) if found else None


def parse_tristate(text: Optional[str]) -> Optional[bool]:
    """A yes / no / not recorded select."""
    return {"yes": True, "no": False}.get((text or "").strip().lower())


def _parse_rating(text: Optional[str]) -> Optional[InspectionRating]:
    text = (text or "").strip().upper()
    if not text:
        return None
    try:
        return InspectionRating(text)
    except ValueError:
        raise ServiceError("inspections.errors.invalid_rating")


def _parse_date(text, required: bool, error: str) -> Optional[date]:
    if isinstance(text, date):
        return text
    text = (text or "").strip()
    if not text:
        if required:
            raise ServiceError(error)
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ServiceError(error)


def _clean_text(text: Optional[str], limit: int, error: str) -> Optional[str]:
    text = (text or "").strip()
    if len(text) > limit:
        raise ServiceError(error, max=limit)
    return text or None


# ---------------------------------------------------------------------------
# Rounds
# ---------------------------------------------------------------------------

async def list_rounds(db: AsyncSession) -> List[InspectionRound]:
    """Open rounds first, newest first within each."""
    rounds = (await db.scalars(select(InspectionRound).order_by(InspectionRound.created_at.desc()))).all()
    return sorted(rounds, key=lambda r: r.closed_at is not None)


async def get_round(db: AsyncSession, round_id: str) -> InspectionRound:
    round_ = await db.get(InspectionRound, round_id) if round_id else None
    if round_ is None:
        raise ServiceError("inspections.errors.round_not_found", http_status=404)
    return round_


async def save_round(db: AsyncSession, round_: Optional[InspectionRound], *, name: str, planned_on=None,
                     notes: str = "") -> InspectionRound:
    name = (name or "").strip()
    if not name:
        raise ServiceError("inspections.errors.name_required")
    if len(name) > NAME_MAX:
        raise ServiceError("inspections.errors.name_too_long", max=NAME_MAX)
    if round_ is None:
        round_ = InspectionRound()
        db.add(round_)
    round_.name = name
    round_.planned_on = _parse_date(planned_on, False, "inspections.errors.invalid_date")
    round_.notes = _clean_text(notes, NOTES_MAX, "inspections.errors.notes_too_long")
    await db.flush()
    return round_


async def set_round_closed(db: AsyncSession, round_: InspectionRound, closed: bool) -> None:
    round_.closed_at = datetime.now(timezone.utc) if closed else None
    await db.flush()


async def delete_round(db: AsyncSession, round_: InspectionRound) -> None:
    """Only an empty round: a round's inspections are the record of the walk."""
    if await db.scalar(select(Inspection.id).where(Inspection.round_id == round_.id).limit(1)):
        raise ServiceError("inspections.errors.round_not_empty", http_status=409)
    await db.delete(round_)
    await db.flush()


@dataclass
class RoundProgress:
    checked: List[Inspection]
    open_parcels: List[Parcel]

    @property
    def total(self) -> int:
        return len(self.checked) + len(self.open_parcels)


async def round_progress(db: AsyncSession, round_: InspectionRound) -> RoundProgress:
    """Which active plots are checked in this round and which are still open.
    Common areas and terminated plots aren't expected, but a check-up of
    one still shows under "checked"."""
    checked = list((await db.scalars(
        select(Inspection).options(selectinload(Inspection.parcel))
        .where(Inspection.round_id == round_.id)
    )).all())
    checked.sort(key=lambda i: i.parcel.plot_number or "")
    done = {i.parcel_id for i in checked}
    active = (await db.scalars(
        select(Parcel).where(Parcel.status == ParcelStatus.ACTIVE).order_by(Parcel.plot_number)
    )).all()
    return RoundProgress(checked=checked, open_parcels=[p for p in active if p.id not in done])


# ---------------------------------------------------------------------------
# Inspections
# ---------------------------------------------------------------------------

async def get_inspection(db: AsyncSession, inspection_id: str) -> Inspection:
    inspection = await db.scalar(
        select(Inspection).options(selectinload(Inspection.parcel), selectinload(Inspection.round))
        .where(Inspection.id == inspection_id)
    )
    if inspection is None:
        raise ServiceError("inspections.errors.not_found", http_status=404)
    return inspection


async def _checklist_ratings(db: AsyncSession, submitted: Dict[str, Optional[str]]) -> List[str]:
    """The submitted RATING values of the active checklist, validated."""
    fields = await cf.list_fields(db, TARGET)
    return [cf.parse_input(f, submitted.get(f.id)) for f in fields if f.kind == CustomFieldKind.RATING]


async def save_inspection(
    db: AsyncSession, inspection: Optional[Inspection], *, parcel_id: str, inspected_on, round_id: str = "",
    inspectors: str = "", member_present=None, seen_inside=None, overall: str = "", notes: str = "",
    checklist: Optional[Dict[str, Optional[str]]] = None, user_id: Optional[str] = None,
) -> Inspection:
    """Creates or updates an inspection with its checklist ({field id: text},
    None = leave the checklist alone). An empty overall rating becomes the
    worst checklist rating. Everything is validated before anything is written."""
    parcel = await db.get(Parcel, parcel_id) if parcel_id else None
    if parcel is None or parcel.status == ParcelStatus.DELETED:
        raise ServiceError("inspections.errors.parcel_required")
    round_ = await get_round(db, round_id) if round_id else None
    if round_ is not None:
        clash = await db.scalar(select(Inspection.id).where(
            Inspection.round_id == round_.id, Inspection.parcel_id == parcel.id,
            Inspection.id != (inspection.id if inspection else ""),
        ))
        if clash:
            raise ServiceError("inspections.errors.already_checked", plot=parcel.plot_number or "")
    inspected_on = _parse_date(inspected_on, True, "inspections.errors.date_required")
    inspectors = _clean_text(inspectors, INSPECTORS_MAX, "inspections.errors.inspectors_too_long")
    notes = _clean_text(notes, NOTES_MAX, "inspections.errors.notes_too_long")
    rating = _parse_rating(overall)
    if checklist is not None:
        ratings = await _checklist_ratings(db, checklist)
        if rating is None and worst_rating(ratings):
            rating = InspectionRating(worst_rating(ratings))

    if inspection is None:
        inspection = Inspection(created_by_id=user_id)
        db.add(inspection)
    inspection.parcel_id = parcel.id
    inspection.round_id = round_.id if round_ else None
    inspection.inspected_on = inspected_on
    inspection.inspectors = inspectors
    inspection.member_present = member_present
    inspection.seen_inside = seen_inside
    inspection.overall = rating
    inspection.notes = notes
    await db.flush()
    if checklist is not None:
        await cf.save_values(db, TARGET, inspection.id, checklist, user_id)
    return inspection


async def delete_inspection(db: AsyncSession, inspection: Inspection) -> None:
    await db.delete(inspection)  # checklist values cascade in the database
    await db.flush()


def filtered_query(*, round_id: str = "", parcel_id: str = "", date_from=None, date_to=None, overall: str = "",
                   cf_field: str = "", cf_value: str = ""):
    """The inspection list, newest first; shared by the page and the API."""
    query = select(Inspection).options(selectinload(Inspection.parcel), selectinload(Inspection.round))
    if round_id:
        query = query.where(Inspection.round_id == round_id)
    if parcel_id:
        query = query.where(Inspection.parcel_id == parcel_id)
    if date_from:
        query = query.where(Inspection.inspected_on >= date_from)
    if date_to:
        query = query.where(Inspection.inspected_on <= date_to)
    if overall in RATINGS:
        query = query.where(Inspection.overall == InspectionRating(overall))
    custom = cf.filter_condition(TARGET, Inspection.id, *cf.clean_filter(cf_field, cf_value))
    if custom is not None:
        query = query.where(custom)
    return query.order_by(Inspection.inspected_on.desc(), Inspection.created_at.desc())


# ---------------------------------------------------------------------------
# Comparison with the previous inspection
# ---------------------------------------------------------------------------

async def previous_inspection(db: AsyncSession, inspection: Inspection) -> Optional[Inspection]:
    """The same plot's inspection before this one (by date, then by entry)."""
    return await db.scalar(
        select(Inspection).options(selectinload(Inspection.round))
        .where(
            Inspection.parcel_id == inspection.parcel_id, Inspection.id != inspection.id,
            (Inspection.inspected_on < inspection.inspected_on)
            | ((Inspection.inspected_on == inspection.inspected_on) & (Inspection.created_at < inspection.created_at)),
        )
        .order_by(Inspection.inspected_on.desc(), Inspection.created_at.desc())
        .limit(1)
    )


async def latest_for_parcel(db: AsyncSession, parcel_id: str) -> Optional[Inspection]:
    return await db.scalar(
        select(Inspection).where(Inspection.parcel_id == parcel_id)
        .order_by(Inspection.inspected_on.desc(), Inspection.created_at.desc()).limit(1)
    )


def change(kind: Optional[CustomFieldKind], before, now) -> str:
    """better / worse / same / changed, or new when there was nothing before."""
    if before == now:
        return "same"
    if before is None:
        return "new"
    if kind == CustomFieldKind.RATING and before in RATINGS and now in RATINGS:
        diff = RATINGS.index(now) - RATINGS.index(before)
        return "better" if diff > 0 else "worse" if diff < 0 else "same"
    return "same" if before == now else "changed"


@dataclass
class ComparisonRow:
    field: Optional[CustomField]  # None for the overall rating
    before: object
    now: object
    change: str


async def comparison(db: AsyncSession, inspection: Inspection, previous: Optional[Inspection]) -> List[ComparisonRow]:
    """The overall rating, then one row per active checklist item. With no
    previous inspection every change is "none"."""
    fields = await cf.list_fields(db, TARGET)
    now_values = await cf.load_values(db, TARGET, inspection.id)
    before_values = await cf.load_values(db, TARGET, previous.id) if previous else {}

    def rating(i: Optional[Inspection]):
        return i.overall.value if i and i.overall else None

    rows = [ComparisonRow(None, rating(previous), rating(inspection),
                          change(CustomFieldKind.RATING, rating(previous), rating(inspection)) if previous else "none")]
    for f in fields:
        before = cf.raw_value(f, before_values.get(f.id))
        now = cf.raw_value(f, now_values.get(f.id))
        rows.append(ComparisonRow(f, before, now, change(f.kind, before, now) if previous else "none"))
    return rows


async def apply_suggested_overall(db: AsyncSession, inspection: Inspection) -> None:
    """Sets the overall rating to the worst stored checklist rating (the API
    path, where the checklist is saved by key after the inspection)."""
    fields = {f.id: f for f in await cf.list_fields(db, TARGET) if f.kind == CustomFieldKind.RATING}
    values = await cf.load_values(db, TARGET, inspection.id)
    worst = worst_rating(v.value_text for fid, v in values.items() if fid in fields)
    inspection.overall = InspectionRating(worst) if worst else None
    await db.flush()
