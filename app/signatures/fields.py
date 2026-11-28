"""Which Parcella data a signing service's form field can carry (ADR 0149).

One map per document, both directions: a field mapped to a source is
prefilled from the member or applicant, and what the signer typed comes
back to the same source. Applicants only have name, email and phone; the
rest stays empty in the form and is kept on the request until "Assign a
parcel" turns the applicant into a member (app/services/signatures.py).
"""
from dataclasses import dataclass
from datetime import date
from typing import Optional

from app.models import Applicant, Member


@dataclass(frozen=True)
class Source:
    key: str
    # False: shown in the form, never written back (derived values).
    writable: bool = True


SOURCES = (
    Source("first_name"),
    Source("last_name"),
    Source("full_name", writable=False),
    Source("email"),
    Source("phone"),
    Source("date_of_birth"),
    Source("street"),
    Source("postal_code"),
    Source("city"),
    Source("plot_numbers", writable=False),
)
SOURCE_KEYS = tuple(s.key for s in SOURCES)
WRITABLE = frozenset(s.key for s in SOURCES if s.writable)
# Member columns a returned value can go into directly.
MEMBER_COLUMNS = ("first_name", "last_name", "date_of_birth", "street", "postal_code", "city")


def _primary(items, attr: str) -> Optional[str]:
    items = list(items or [])
    if not items:
        return None
    chosen = next((i for i in items if i.is_primary), items[0])
    return getattr(chosen, attr)


def member_value(member: Member, key: str, email: Optional[str] = None) -> Optional[str]:
    """The member's current value for a source, as text (dates ISO, which
    is what DocuSeal's date fields take). `email`: the address the request
    goes to, if one was picked."""
    if key == "full_name":
        return member.full_name
    if key == "email":
        return email or _primary(member.email_addresses, "address")
    if key == "phone":
        return _primary(member.phone_numbers, "number")
    if key == "plot_numbers":
        plots = sorted({a.parcel.plot_number for a in member.parcel_assignments if a.is_current and a.parcel})
        return ", ".join(plots) or None
    value = getattr(member, key, None)
    if isinstance(value, date):
        return value.isoformat()
    return value or None


def applicant_value(applicant: Applicant, key: str) -> Optional[str]:
    if key == "full_name":
        name = " ".join(p for p in (applicant.first_name, applicant.last_name) if p)
        return name or None
    if key in ("first_name", "last_name", "email", "phone"):
        return getattr(applicant, key) or None
    return None


def parse_date(value: str) -> Optional[date]:
    """DocuSeal sends dates as YYYY-MM-DD; anything else isn't a date we
    write into the member's data."""
    try:
        return date.fromisoformat((value or "").strip()[:10])
    except ValueError:
        return None


def normalized(key: str, value: Optional[str]) -> str:
    """For comparing a returned value with the stored one."""
    value = (value or "").strip()
    if key == "email":
        return value.lower()
    if key == "phone":
        return "".join(ch for ch in value if ch.isdigit() or ch == "+")
    if key == "date_of_birth":
        parsed = parse_date(value)
        return parsed.isoformat() if parsed else value
    return " ".join(value.split()).casefold()
