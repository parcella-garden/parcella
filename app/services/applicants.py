"""
Shared applicant business logic, called by app/routers/applicants.py
(HTML), app/routers/api_applicants.py (API) and the public form/JSON
endpoints in app/routers/api_public.py -- see ADR 0070 for the split.

Small on purpose: normalize what an applicant typed, record status
changes in the audit log, and the one deliberate exception to
historization -- applicants can be hard-deleted (ADR 0091).
"""
import re
import time as time_module
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone
from typing import Optional, Sequence, Union

from email_validator import EmailNotValidError, validate_email
from markupsafe import Markup, escape
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.branding import DEFAULT_CLUB_NAME
from app.change_tracker import ChangeTracker
from app.email_service import send_email
from app.i18n import translate
from app.models import (
    Applicant, ApplicantSource, ApplicantStatus, ChangeHistory, ClubSetting, ExternalContact, ExternalContactTag,
    external_contact_tag_links,
)
from app.services.errors import ServiceError

# Fields whose changes are worth an audit-log entry. Contact data and
# the board note are edited freely and would only add noise; the
# application date decides the waiting-list order (issue #240), so a
# change to it is recorded like a status change.
_TRACKED_FIELDS = ["status", "applied_at"]


def _clean(value: Optional[str]) -> Optional[str]:
    """Blank counts as absent -- HTML forms send untouched fields as ""."""
    value = (value or "").strip()
    return value or None


def normalize_email(value: Optional[str]) -> str:
    try:
        return validate_email((value or "").strip(), check_deliverability=False).normalized
    except EmailNotValidError:
        raise ServiceError("applicants.errors.invalid_email")


def parse_applied_at(
    value: Union[None, str, date, datetime], current: Optional[datetime] = None,
) -> Optional[datetime]:
    """The application date as entered by the board (issue #240): a
    date from the HTML form (YYYY-MM-DD) or a datetime from the API.
    Returns None for "leave it as it is" -- blank, or the same calendar
    day as `current`, so re-saving the form never loses the original
    time of a web application. A bare date is stored as midnight UTC,
    the zone every applied_at is displayed in. Future dates are refused:
    nobody can have applied tomorrow -- a date against the server's
    date.today() (what the form's max= uses), a datetime against now.
    Datetimes are normalized to UTC, so the same instant sent with
    another offset isn't logged as a change."""
    if value is None or value == "":
        return None
    if isinstance(value, str):
        try:
            value = date.fromisoformat(value.strip())
        except ValueError:
            raise ServiceError("applicants.errors.invalid_applied_at")
    if isinstance(value, datetime):
        new = (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
        if new > datetime.now(timezone.utc):
            raise ServiceError("applicants.errors.applied_at_in_future")
        return new
    if value > date.today():
        raise ServiceError("applicants.errors.applied_at_in_future")
    if current is not None and current.astimezone(timezone.utc).date() == value:
        return None
    return datetime.combine(value, time.min, tzinfo=timezone.utc)


async def create_applicant(
    db, *, email: str, first_name: Optional[str] = None, last_name: Optional[str] = None,
    phone: Optional[str] = None, message: Optional[str] = None, board_note: Optional[str] = None,
    source: ApplicantSource = ApplicantSource.WEBSITE, consent_given: bool = False,
    created_by_id: Optional[str] = None,
    applied_at: Union[None, str, date, datetime] = None,
) -> Applicant:
    applied = parse_applied_at(applied_at)
    applicant = Applicant(
        email=normalize_email(email),
        first_name=_clean(first_name), last_name=_clean(last_name),
        phone=_clean(phone), message=_clean(message), board_note=_clean(board_note),
        source=source, status=ApplicantStatus.NEW,
        consent_at=datetime.now(timezone.utc) if consent_given else None,
        created_by_id=created_by_id,
    )
    if applied is not None:
        applicant.applied_at = applied
    db.add(applicant)
    await db.commit()
    await db.refresh(applicant)
    return applicant


async def update_applicant(
    db, applicant: Applicant, *, changed_by_id: Optional[str], **changes,
) -> Applicant:
    """Applies the given fields (any of email, first_name, last_name,
    phone, message, board_note, status, applied_at); fields not passed
    stay as they are. A status or application-date change is written
    to change_history."""
    tracker = ChangeTracker(applicant, "Applicant", _TRACKED_FIELDS)

    if "email" in changes:
        applicant.email = normalize_email(changes.pop("email"))
    new_status = changes.pop("status", None)
    if "applied_at" in changes:
        applied = parse_applied_at(changes.pop("applied_at"), current=applicant.applied_at)
        if applied is not None:
            applicant.applied_at = applied
    for field in ("first_name", "last_name", "phone", "message", "board_note"):
        if field in changes:
            setattr(applicant, field, _clean(changes.pop(field)))
    if changes:
        raise ValueError(f"Unknown applicant fields: {sorted(changes)}")

    if new_status is not None:
        new_status = ApplicantStatus(new_status)
        if new_status != applicant.status:
            applicant.status = new_status
            applicant.status_changed_at = datetime.now(timezone.utc)

    await tracker.commit(db, changed_by_id)
    await db.commit()
    await db.refresh(applicant)
    return applicant


async def delete_applicant(db, applicant: Applicant) -> None:
    """Hard delete -- see ADR 0091. Its custom field
    values go by cascade, its change_history rows here: they can hold old
    values of custom fields (issue #523)."""
    await db.execute(delete(ChangeHistory).where(
        ChangeHistory.entity_type == "Applicant", ChangeHistory.entity_id == applicant.id,
    ))
    await db.delete(applicant)
    await db.commit()


# ---------------------------------------------------------------------------
# Contacting a new applicant by email (issue #267): a boilerplate text,
# edited per send, goes out over SMTP, then the status moves NEW ->
# CONTACTED. The text is the club's own (Admin settings -> Applicants)
# or, left blank there, a translated default.
# ---------------------------------------------------------------------------

CONTACT_TEMPLATE_SETTING = "applicant_contact_template"
_MAX_CONTACT_BODY = 20000


async def contact_template(db, lang: str) -> str:
    """The text the "Contact applicant" box starts from, placeholders
    still in it."""
    stored = await db.scalar(select(ClubSetting.value).where(ClubSetting.key == CONTACT_TEMPLATE_SETTING))
    return (stored or "").strip() or translate("applicants.contact.default_body", lang)


async def fill_contact_template(db, template: str, applicant: Applicant) -> str:
    """Replaces {name} (first + last name) and {club} (the club's name).
    Plain str.replace, never str.format(): the text is the board's own
    and may contain any other braces. Without a name, "{name}" goes
    away together with the space before it, so "Hello {name}," reads
    "Hello,"."""
    name = " ".join(part for part in (applicant.first_name, applicant.last_name) if part)
    if not name:
        template = re.sub(r"[ \t]*\{name\}", "", template)
    club = await db.scalar(select(ClubSetting.value).where(ClubSetting.key == "verein_name"))
    return template.replace("{name}", name).replace("{club}", club or DEFAULT_CLUB_NAME)


async def send_contact_email(
    db, applicant: Applicant, *, body: Optional[str], lang: str, changed_by_id: Optional[str],
) -> Applicant:
    """Emails `body` to the applicant and sets the status to CONTACTED.
    Only for NEW applications -- the button is the first step of the
    workflow, not a general mailer (that's "Write to the selected
    applicants", ADR 0112). When SMTP fails, nothing changes, so the
    board can try again."""
    if applicant.status != ApplicantStatus.NEW:
        raise ServiceError("applicants.contact.errors.not_new", http_status=409)
    body = (body or "").strip()
    if not body:
        raise ServiceError("applicants.contact.errors.empty_body")
    if len(body) > _MAX_CONTACT_BODY:
        raise ServiceError("applicants.contact.errors.body_too_long")

    html = f'<html><body style="font-family: sans-serif;">{escape(body).replace(chr(10), Markup("<br>"))}</body></html>'
    sent = await send_email(
        applicant.email, translate("email.applicant_contact.subject", lang), html, text_body=body, db=db,
    )
    if not sent:
        raise ServiceError("applicants.contact.errors.send_failed", http_status=502)
    return await update_applicant(db, applicant, changed_by_id=changed_by_id, status=ApplicantStatus.CONTACTED)


# ---------------------------------------------------------------------------
# Automatic deletion after a set time (issue #255): every application,
# whatever its status, whose status hasn't changed for the configured
# number of months is hard-deleted (ADR 0091), its change_history rows
# with it. No cron job and no email to anyone -- regular site use
# triggers it (see maybe_purge_expired_applicants()).
# ---------------------------------------------------------------------------

RETENTION_SETTING = "applicant_retention_months"
_PURGE_INTERVAL_SECONDS = 3600
_last_purge: Optional[float] = None


def parse_retention_months(value: Optional[str]) -> Optional[int]:
    """The setting as stored: a whole number of months, or None for
    "keep forever" (blank, 0, negative or garbage)."""
    try:
        months = int((value or "").strip())
    except ValueError:
        return None
    return months if months > 0 else None


def _months_before(moment: datetime, months: int) -> datetime:
    """Same day `months` calendar months earlier, clamped to the end of
    a shorter month (31 March minus one month is 28/29 February)."""
    total = moment.year * 12 + moment.month - 1 - months
    year, month = divmod(total, 12)
    month += 1
    next_month_first = date(year + month // 12, month % 12 + 1, 1)
    last_day = (next_month_first - date.resolution).day
    return moment.replace(year=year, month=month, day=min(moment.day, last_day))


async def purge_expired_applicants(db: AsyncSession, now: Optional[datetime] = None) -> int:
    """Deletes every applicant whose last status change -- or, if the
    status never changed, the application date -- lies more than the
    configured number of months back. Returns how many went."""
    months = parse_retention_months(
        await db.scalar(select(ClubSetting.value).where(ClubSetting.key == RETENTION_SETTING))
    )
    if months is None:
        return 0
    cutoff = _months_before(now or datetime.now(timezone.utc), months)
    expired_ids = (await db.scalars(
        select(Applicant.id).where(func.coalesce(Applicant.status_changed_at, Applicant.applied_at) < cutoff)
    )).all()
    if not expired_ids:
        return 0
    await db.execute(delete(ChangeHistory).where(
        ChangeHistory.entity_type == "Applicant", ChangeHistory.entity_id.in_(expired_ids),
    ))
    await db.execute(delete(Applicant).where(Applicant.id.in_(expired_ids)))
    await db.commit()
    return len(expired_ids)


async def maybe_purge_expired_applicants(db: AsyncSession) -> None:
    """Called on every logged-in request (request_context_middleware,
    app/main.py), but runs the purge at most once an hour per process --
    a day's precision is all a retention period measured in months
    needs."""
    global _last_purge
    now = time_module.monotonic()
    if _last_purge is not None and now - _last_purge < _PURGE_INTERVAL_SECONDS:
        return
    _last_purge = now
    await purge_expired_applicants(db)


# ---------------------------------------------------------------------------
# Red flag (ADR 0098): an applicant who matches an external contact that
# carries the club's chosen "red flag" tag -- by name, email or phone,
# any one is enough. Computed live on every list/detail view, never
# stored: applicants get hard-deleted (ADR 0091), and a contact flagged
# later must still show up on an older application.
# ---------------------------------------------------------------------------

RED_FLAG_TAG_SETTING = "applicant_red_flag_tag_id"


@dataclass
class RedFlagMatch:
    contact: ExternalContact
    fields: list[str] = field(default_factory=list)  # "name", "email", "phone"


def _name_key(first: Optional[str], last: Optional[str]) -> Optional[str]:
    if not (first or "").strip() or not (last or "").strip():
        return None
    return " ".join(f"{first} {last}".lower().split())


def _phone_key(number: Optional[str]) -> Optional[str]:
    """Digits only, so "0170 999" and "0170-999" match -- a normalization
    used for this check only; the search elsewhere stays plain text."""
    digits = re.sub(r"\D", "", number or "")
    return digits or None


async def load_red_flag_tag(db: AsyncSession) -> Optional[ExternalContactTag]:
    """The chosen tag, or None if none is chosen or it was deleted since."""
    tag_id = await db.scalar(select(ClubSetting.value).where(ClubSetting.key == RED_FLAG_TAG_SETTING))
    return await db.get(ExternalContactTag, tag_id) if tag_id else None


async def save_red_flag_tag(db: AsyncSession, tag_id: Optional[str]) -> None:
    if tag_id and await db.get(ExternalContactTag, tag_id) is None:
        raise ServiceError("external_contacts.tags.errors.not_found", http_status=404)
    entry = await db.scalar(select(ClubSetting).where(ClubSetting.key == RED_FLAG_TAG_SETTING))
    if entry is None:
        entry = ClubSetting(key=RED_FLAG_TAG_SETTING, description="External-contact tag that flags matching applicants")
        db.add(entry)
    entry.value = tag_id or ""
    await db.flush()


async def find_red_flags(db: AsyncSession, applicants: Sequence[Applicant]) -> dict[str, list[RedFlagMatch]]:
    """Applicant id -> the flagged contacts it matches (only applicants
    with at least one match appear). A flagged company flags its people
    too (ADR 0110)."""
    tag = await load_red_flag_tag(db)
    if tag is None or not applicants:
        return {}
    tagged_ids = select(external_contact_tag_links.c.contact_id).where(external_contact_tag_links.c.tag_id == tag.id)
    contacts = (await db.scalars(
        select(ExternalContact)
        .options(selectinload(ExternalContact.email_addresses), selectinload(ExternalContact.phone_numbers))
        .where(
            ExternalContact.deleted_at.is_(None),
            or_(ExternalContact.id.in_(tagged_ids), ExternalContact.company_id.in_(tagged_ids)),
        )
    )).all()
    if not contacts:
        return {}

    keyed = []
    for contact in contacts:
        keyed.append((
            contact,
            _name_key(contact.first_name, contact.last_name),
            {e.address.lower() for e in contact.email_addresses if e.address},
            {key for key in (_phone_key(p.number) for p in contact.phone_numbers) if key},
        ))

    flags: dict[str, list[RedFlagMatch]] = {}
    for applicant in applicants:
        name = _name_key(applicant.first_name, applicant.last_name)
        email = (applicant.email or "").lower()
        phone = _phone_key(applicant.phone)
        for contact, contact_name, contact_emails, contact_phones in keyed:
            fields = [
                label for label, hit in (
                    ("name", name is not None and name == contact_name),
                    ("email", bool(email) and email in contact_emails),
                    ("phone", phone is not None and phone in contact_phones),
                ) if hit
            ]
            if fields:
                flags.setdefault(applicant.id, []).append(RedFlagMatch(contact, fields))
    return flags
