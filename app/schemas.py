"""
Pydantic schemas for the REST API.

The separation from DB models (app/models/) is deliberate: it lets
us keep API contracts stable even as internal models change, and have
different fields for creation vs. response.
"""
from datetime import date, datetime
from typing import Dict, Optional, List
from decimal import Decimal

from pydantic import BaseModel, EmailStr, ConfigDict, Field, field_validator

from app.models import (
    DepositPaymentKind,
    ApplicantSource, ApplicantStatus, ExternalContactKind, InsurancePricingMode, ParcelStatus, UserRole, TaskPriority,
    TASK_TAG_COLORS, TASK_TAG_DEFAULT_COLOR,
)


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    name: str
    role: UserRole
    is_active: bool
    avatar_filename: Optional[str] = None
    # True while the account is still on the initial-setup password and
    # can neither use the web UI nor obtain an API token (see
    # app/routers/api_auth.py).
    must_change_password: bool = False


# ---------------------------------------------------------------------------
# Phone / Email (sub-objects of Member)
# ---------------------------------------------------------------------------

class PhoneBase(BaseModel):
    number: str = Field(..., max_length=50)
    label: Optional[str] = Field(None, max_length=50)
    is_primary: bool = False


class PhoneCreate(PhoneBase):
    pass


class PhoneOut(PhoneBase):
    model_config = ConfigDict(from_attributes=True)
    id: str


class EmailAddressBase(BaseModel):
    address: EmailStr
    label: Optional[str] = Field(None, max_length=50)
    is_primary: bool = False


class EmailAddressCreate(EmailAddressBase):
    pass


class EmailAddressOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    address: str
    label: Optional[str] = None
    is_primary: bool


# ---------------------------------------------------------------------------
# Member
# ---------------------------------------------------------------------------

class MemberBase(BaseModel):
    first_name: str = Field(..., max_length=100)
    last_name: str = Field(..., max_length=100)
    date_of_birth: Optional[date] = None
    street: Optional[str] = Field(None, max_length=255)
    postal_code: Optional[str] = Field(None, max_length=10)
    city: Optional[str] = Field(None, max_length=100)
    iban: Optional[str] = Field(None, max_length=34)
    member_since: Optional[date] = None
    member_until: Optional[date] = None
    email_notifications: bool = True
    birthday_present_declined: bool = False
    notes: Optional[str] = None


class MemberCreate(MemberBase):
    pass


class MemberUpdate(BaseModel):
    """All fields optional -- for PATCH-style partial updates via PUT."""
    first_name: Optional[str] = Field(None, max_length=100)
    last_name: Optional[str] = Field(None, max_length=100)
    date_of_birth: Optional[date] = None
    street: Optional[str] = Field(None, max_length=255)
    postal_code: Optional[str] = Field(None, max_length=10)
    city: Optional[str] = Field(None, max_length=100)
    iban: Optional[str] = Field(None, max_length=34)
    member_since: Optional[date] = None
    member_until: Optional[date] = None
    email_notifications: Optional[bool] = None
    birthday_present_declined: Optional[bool] = None
    notes: Optional[str] = None


class MemberAssignmentBrief(BaseModel):
    """Compact parcel info nested inside a member response."""
    model_config = ConfigDict(from_attributes=True)
    parcel_id: str
    plot_number: str
    is_invoice_address: bool


class MemberOut(MemberBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime
    updated_at: datetime
    is_active: bool
    phone_numbers: List[PhoneOut] = []
    email_addresses: List[EmailAddressOut] = []


class CustomFieldOut(BaseModel):
    """A custom field definition (issue #443, ADR 0147). Values are
    addressed by `key`, which stays when the label changes; a sub-field
    names its group in `group`."""
    model_config = ConfigDict(from_attributes=True)
    key: str
    label: str
    kind: str
    group: Optional[str] = None
    unit: Optional[str] = None
    options: Optional[List[str]] = None
    required: bool
    help_text: Optional[str] = None


class MemberTagOut(BaseModel):
    """A free-form member label (issue #241, ADR 0093)."""
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    # {language code: name}, ADR 0098; None without translations.
    translations: Optional[Dict[str, str]] = None


class MemberTagAssign(BaseModel):
    """Tag a member: an existing tag by id, or by name (reuses a tag of
    that name, any case, or creates it). Exactly one of the two."""
    tag_id: Optional[str] = None
    name: Optional[str] = Field(None, max_length=100)


class MemberTagRename(BaseModel):
    name: str = Field(..., max_length=100)


class MemberDetailOut(MemberOut):
    """Extended view including assigned parcels and tags, for GET /members/{id}."""
    parcels: List[MemberAssignmentBrief] = []
    tags: List[MemberTagOut] = []


# ---------------------------------------------------------------------------
# External contacts (docs/module-external-contacts.md, ADR 0096)
# ---------------------------------------------------------------------------

class ExternalContactBase(BaseModel):
    # COMPANY or PERSON (ADR 0110); left out on create, a contact with a
    # first or last name is a person.
    kind: Optional[ExternalContactKind] = None
    # A company's name -- or, on a person, the name of its company:
    # linked if it exists (ignoring case), created otherwise.
    company_name: Optional[str] = Field(None, max_length=255)
    first_name: Optional[str] = Field(None, max_length=100)
    last_name: Optional[str] = Field(None, max_length=100)
    # Persons only: the company by id (wins over company_name), and the role there.
    company_id: Optional[str] = None
    position: Optional[str] = Field(None, max_length=100)
    street: Optional[str] = Field(None, max_length=255)
    postal_code: Optional[str] = Field(None, max_length=10)
    city: Optional[str] = Field(None, max_length=100)
    iban: Optional[str] = Field(None, max_length=34)
    # A company's; on a person it only fills in a company without one.
    # "example.org" is stored as "https://example.org".
    website: Optional[str] = Field(None, max_length=2048)
    notes: Optional[str] = None


class ExternalContactCreate(ExternalContactBase):
    pass


class ExternalContactUpdate(ExternalContactBase):
    """All fields optional -- partial update. The kind can't change; on
    a person, company_name re-links the company by name ("" unlinks)."""


class ExternalContactTagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    # {language code: name}, ADR 0098; None without translations.
    translations: Optional[Dict[str, str]] = None
    # Set on a built-in tag, e.g. "contact_person" (ADR 0161): can't be deleted.
    system_key: Optional[str] = None


class ContactMemberAssign(BaseModel):
    member_id: str
    remark: Optional[str] = Field(None, max_length=200)


class ContactMemberOut(BaseModel):
    member_id: str
    member_name: str
    remark: Optional[str] = None


class ExternalContactOut(ExternalContactBase):
    model_config = ConfigDict(from_attributes=True)
    kind: ExternalContactKind
    # A person's company name, read from the company.
    company_name: Optional[str] = Field(None, validation_alias="organisation_name")
    id: str
    created_at: datetime
    updated_at: datetime
    phone_numbers: List[PhoneOut] = []
    email_addresses: List[EmailAddressOut] = []
    tags: List[ExternalContactTagOut] = []


# ---------------------------------------------------------------------------
# Parcel
# ---------------------------------------------------------------------------

class ParcelBase(BaseModel):
    plot_number: str = Field(..., max_length=20)
    area_sqm: Optional[Decimal] = None
    latitude: Optional[Decimal] = None
    longitude: Optional[Decimal] = None
    notes: Optional[str] = None


class ParcelCreate(ParcelBase):
    pass


class ParcelUpdate(BaseModel):
    plot_number: Optional[str] = Field(None, max_length=20)
    area_sqm: Optional[Decimal] = None
    latitude: Optional[Decimal] = None
    longitude: Optional[Decimal] = None
    status: Optional[ParcelStatus] = None
    termination_note: Optional[str] = None
    notes: Optional[str] = None


class ParcelAssignmentBrief(BaseModel):
    """Kompakte Member-Info innerhalb einer Parcel-Antwort."""
    model_config = ConfigDict(from_attributes=True)
    member_id: str
    name: str
    is_invoice_address: bool


class ParcelOut(ParcelBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    status: ParcelStatus
    termination_note: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ParcelAgreementIn(BaseModel):
    """A special agreement with the parcel's leaseholders (ADR 0164)."""
    text: str = Field(..., max_length=2000)
    valid_from: Optional[date] = None  # default: today
    ended_on: Optional[date] = None


class ParcelAgreementUpdate(BaseModel):
    text: Optional[str] = Field(None, max_length=2000)
    valid_from: Optional[date] = None
    ended_on: Optional[date] = None


class ParcelAgreementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    parcel_id: str
    text: str
    valid_from: date
    ended_on: Optional[date] = None


class ParcelDepositIn(BaseModel):
    """The deposit agreed with the parcel's leaseholders (ADR 0165)."""
    amount: Optional[Decimal] = None  # default: worked out from the club's rates
    valid_from: Optional[date] = None  # default: when the tenancy began
    ended_on: Optional[date] = None


class ParcelDepositUpdate(BaseModel):
    amount: Optional[Decimal] = None
    valid_from: Optional[date] = None
    ended_on: Optional[date] = None


class ParcelDepositOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    parcel_id: str
    amount: Decimal
    valid_from: date
    ended_on: Optional[date] = None


class DepositPaymentIn(BaseModel):
    """Money for a deposit (ADR 0166): received, paid back or kept back."""
    kind: DepositPaymentKind
    amount: Decimal
    paid_on: date
    note: Optional[str] = None  # the reason, required for KEPT
    account_id: Optional[str] = None


class DepositPaymentOut(DepositPaymentIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    deposit_id: str


class ParcelDetailOut(ParcelOut):
    members: List[ParcelAssignmentBrief] = []


# ---------------------------------------------------------------------------
# Member-Parcel assignment
# ---------------------------------------------------------------------------

class AssignmentCreate(BaseModel):
    member_id: str
    parcel_id: str
    is_invoice_address: bool = True
    assigned_from: Optional[date] = None
    assigned_until: Optional[date] = None


class AssignmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    member_id: str
    parcel_id: str
    is_invoice_address: bool
    assigned_from: Optional[date] = None
    assigned_until: Optional[date] = None


# ---------------------------------------------------------------------------
# ClubSetting
# ---------------------------------------------------------------------------

class ClubSettingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    key: str
    value: Optional[str] = None
    description: Optional[str] = None


class ClubSettingUpdate(BaseModel):
    value: Optional[str] = None


# ---------------------------------------------------------------------------
# ClubBoardMember (issue #111)
# ---------------------------------------------------------------------------

class BoardMemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    member_id: str
    full_name: str


# ---------------------------------------------------------------------------
# Generic list response (pagination-ready)
# ---------------------------------------------------------------------------

class PaginatedResponse(BaseModel):
    total: int
    limit: int
    offset: int


# ---------------------------------------------------------------------------
# Work Hours
# ---------------------------------------------------------------------------

class WorkHoursConfigurationBase(BaseModel):
    year: int
    hours_required: Decimal
    rate_per_hour_eur: Decimal
    mode: str = Field("PER_PARCEL", description="PER_PARCEL or PER_MEMBER")
    note: Optional[str] = None


class WorkHoursConfigurationCreate(WorkHoursConfigurationBase):
    pass


class WorkHoursConfigurationOut(WorkHoursConfigurationBase):
    model_config = ConfigDict(from_attributes=True)
    id: str


class ClubRoleBase(BaseModel):
    name: str
    description: Optional[str] = None
    hours_exempt: bool = False
    exemption_reason: Optional[str] = None


class ClubRoleCreate(ClubRoleBase):
    pass


class ClubRoleOut(ClubRoleBase):
    model_config = ConfigDict(from_attributes=True)
    id: str


class MemberClubRoleCreate(BaseModel):
    member_id: str
    club_role_id: str
    year: int
    valid_from: Optional[date] = None
    valid_until: Optional[date] = None
    note: Optional[str] = None


class MemberClubRoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    member_id: str
    club_role_id: str
    year: int
    valid_from: Optional[date] = None
    valid_until: Optional[date] = None
    note: Optional[str] = None


class WorkSessionBase(BaseModel):
    title: str
    description: Optional[str] = None
    type: str = Field("STANDARD", description="STANDARD or SPECIAL")
    date: date
    time_from: Optional[str] = None
    time_until: Optional[str] = None
    max_participants: Optional[int] = None
    hours_per_participant: Optional[Decimal] = None
    signup_deadline_days: Optional[int] = Field(
        None, description="Public self-service signup closes this many days before the session's date; null = only once the date has passed"
    )


class WorkSessionCreate(WorkSessionBase):
    pass


class WorkSessionUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    type: Optional[str] = None
    date: Optional[date] = None
    time_from: Optional[str] = None
    time_until: Optional[str] = None
    max_participants: Optional[int] = None
    hours_per_participant: Optional[Decimal] = None
    signup_deadline_days: Optional[int] = None


class WorkSessionOut(WorkSessionBase):
    model_config = ConfigDict(from_attributes=True)
    id: str


class SessionParticipationCreate(BaseModel):
    member_id: str
    status: str = Field("ATTENDED", description="REGISTERED, ATTENDED or NO_SHOW")
    hours_completed: Optional[Decimal] = None
    note: Optional[str] = None


class SessionParticipationUpdate(BaseModel):
    status: Optional[str] = None
    hours_completed: Optional[Decimal] = None
    note: Optional[str] = None


class SessionParticipationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    session_id: str
    member_id: str
    status: str
    hours_completed: Optional[Decimal] = None
    note: Optional[str] = None


class SponsorshipBase(BaseModel):
    area: str
    description: Optional[str] = None
    credited_hours: Decimal
    valid_from: Optional[date] = None
    valid_until: Optional[date] = None


class SponsorshipCreate(SponsorshipBase):
    member_id: Optional[str] = None


class SponsorshipUpdate(BaseModel):
    member_id: Optional[str] = None
    area: Optional[str] = None
    description: Optional[str] = None
    credited_hours: Optional[Decimal] = None
    valid_from: Optional[date] = None
    valid_until: Optional[date] = None


class SponsorshipOut(SponsorshipBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    member_id: Optional[str] = None


class HoursTransferCreate(BaseModel):
    """Give work hours of `year` from one member to another (issue #243).
    Refused (422) if it exceeds the giver's surplus for that year."""
    giver_member_id: str
    receiver_member_id: str
    year: int
    hours: Decimal = Field(..., gt=0)
    note: Optional[str] = None


class HoursTransferOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    giver_member_id: str
    receiver_member_id: str
    year: int
    hours: Decimal
    note: Optional[str] = None
    created_at: datetime


class TaskBase(BaseModel):
    title: str
    description: Optional[str] = None
    workload: str = "MODERATE"  # LIGHT | MODERATE | DEMANDING


class TaskCreate(TaskBase):
    session_id: Optional[str] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    workload: Optional[str] = None
    session_id: Optional[str] = None
    assigned_participation_id: Optional[str] = None
    is_done: Optional[bool] = None


class TaskOut(TaskBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    session_id: Optional[str] = None
    assigned_participation_id: Optional[str] = None
    is_done: bool


class EvaluationRowOut(BaseModel):
    """One row of the work-hours annual evaluation."""
    label: str
    hours_required: Decimal
    hours_completed: Decimal
    hours_open: Decimal
    amount_due_eur: Decimal
    exempt: bool
    fulfilled: bool


# ---------------------------------------------------------------------------
# Metering (water & electricity) -- medium-agnostic schemas
# ---------------------------------------------------------------------------

class MeteringPointBase(BaseModel):
    type: str = Field(..., description="MAIN_METER, PARCEL or CLUB")
    parcel_id: Optional[str] = None
    label: Optional[str] = None
    notes: Optional[str] = None


class MeteringPointCreate(MeteringPointBase):
    # First meter is created directly alongside it
    number: str
    calibrated_until: Optional[int] = None
    installed_at: Optional[date] = None
    initial_reading: Decimal = Decimal("0")
    factor: Decimal = Field(
        Decimal("1"), gt=0, le=100000, decimal_places=4,
        description="Multiplier from display to real consumption, e.g. 20 for a current-transformer meter (issue #341)",
    )


class MeteringPointUpdate(BaseModel):
    label: Optional[str] = None
    notes: Optional[str] = None
    factor: Optional[Decimal] = Field(None, gt=0, le=100000, decimal_places=4)
    is_active: Optional[bool] = Field(
        None, description="false switches the point off for a while (issue #336); true switches it back on",
    )
    inactive_since: Optional[date] = Field(None, description="When switching off: since when (default today)")


class MeterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    number: str
    is_active: bool
    calibrated_until: Optional[int] = None
    installed_at: Optional[date] = None
    removed_at: Optional[date] = None
    initial_reading: Decimal


class MeteringPointOut(MeteringPointBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    medium: str
    is_active: bool = True
    inactive_since: Optional[date] = None
    factor: Decimal = Decimal("1")


class MeteringPointDetailOut(MeteringPointOut):
    current_meter: Optional[MeterOut] = None
    former_meters: List[MeterOut] = []


class MeteringPriceConfigurationBase(BaseModel):
    medium: str = Field(..., description="WATER or ELECTRICITY")
    year: int
    price_per_unit: Decimal
    note: Optional[str] = None


class MeteringPriceConfigurationCreate(MeteringPriceConfigurationBase):
    pass


class MeteringPriceConfigurationOut(MeteringPriceConfigurationBase):
    model_config = ConfigDict(from_attributes=True)
    id: str


class MeterUpdate(BaseModel):
    """In-place correction of the current meter's own fields -- distinct
    from MeterSwapRequest, which is a physical exchange (new row,
    old one deactivated)."""
    number: Optional[str] = None
    installed_at: Optional[date] = None
    calibrated_until: Optional[int] = None
    initial_reading: Optional[Decimal] = None


class MeterSwapRequest(BaseModel):
    new_number: str
    removed_at: date
    installed_at: date
    calibrated_until: Optional[int] = None
    initial_reading: Decimal = Decimal("0")
    # Issue #354: the old meter's reading on the removal day (recommended;
    # without it the old meter's consumption since its last reading isn't billed).
    final_reading: Optional[Decimal] = None


class MeterReadingCreate(BaseModel):
    year: int
    date: date
    reading: Decimal
    note: Optional[str] = None


class MeterReadingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    meter_id: str
    year: int
    date: date
    reading: Decimal
    note: Optional[str] = None


class MeterReadingRecordedOut(MeterReadingOut):
    """Response of "record reading": the stored reading plus a
    non-blocking plausibility warning (issue #300, ADR 0124) -- None if
    the reading is plausible."""
    warning: Optional[str] = None


class ConsumptionRowOut(BaseModel):
    """One row of the consumption evaluation (MeteringPoint + calculated consumption)."""
    metering_point_id: str
    label: str
    meter_number: Optional[str] = None
    consumption: Optional[Decimal] = None


# ---------------------------------------------------------------------------
# Insurance
# ---------------------------------------------------------------------------

class InsurancePriceIn(BaseModel):
    pricing_mode: InsurancePricingMode
    amount_eur: Decimal
    # Required for per_household, ignored otherwise.
    additional_person_amount_eur: Optional[Decimal] = None


class InsurancePriceOut(InsurancePriceIn):
    model_config = ConfigDict(from_attributes=True)
    year: int


class InsuranceIn(BaseModel):
    name: str
    sort_order: int = 0


class InsurancePackageOut(InsuranceIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    insurance_id: str
    prices: List[InsurancePriceOut]


class InsuranceOut(InsuranceIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    packages: List[InsurancePackageOut]


class InsuranceContractUpdate(BaseModel):
    package_id: str
    valid_from: date
    household_member_ids: List[str] = []
    additional_person_member_ids: List[str] = []


class InsuranceContractCreate(BaseModel):
    parcel_id: str
    package_id: str
    valid_from: date
    # Omitted: everyone at the parcel's shared address is covered.
    household_member_ids: Optional[List[str]] = None
    additional_person_member_ids: List[str] = []


class InsuranceContractChange(BaseModel):
    from_year: int
    # Omitted: the contract ends.
    package_id: Optional[str] = None


class InsuranceContractOut(BaseModel):
    id: str
    parcel_id: str
    insurance_id: str
    package_id: str
    valid_from: date
    valid_until: Optional[date] = None
    needs_check: bool
    household_member_ids: List[str]
    additional_person_member_ids: List[str]


class InsuranceEvaluationOut(InsuranceContractOut):
    year: int
    insured: bool
    household_count: int
    additional_person_count: int
    base_cost_eur: Decimal
    additional_cost_eur: Decimal
    total_cost_eur: Decimal


# ---------------------------------------------------------------------------
# Support / helpdesk (ADR 0107)
# ---------------------------------------------------------------------------

class HelpdeskConversationLinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    provider: str
    external_id: str
    mailbox_id: Optional[str] = None
    subject: str
    customer_email: str
    customer_name: Optional[str] = None
    status: str
    message_count: Optional[int] = None
    member_id: Optional[str] = None
    parcel_id: Optional[str] = None
    task_id: Optional[str] = None
    external_updated_at: datetime
    external_created_at: Optional[datetime] = None
    last_synced_at: datetime


class FreescoutConversationLinkOut(BaseModel):
    """The pre-ADR-0107 shape, kept for the deprecated /api/v1/freescout
    endpoints (HelpdeskConversationLink exposes these names as
    read-only properties)."""
    model_config = ConfigDict(from_attributes=True)
    id: str
    freescout_conversation_id: int
    freescout_mailbox_id: int
    subject: str
    customer_email: str
    customer_name: Optional[str] = None
    freescout_status: str
    message_count: Optional[int] = None
    member_id: Optional[str] = None
    parcel_id: Optional[str] = None
    task_id: Optional[str] = None
    freescout_updated_at: datetime
    last_synced_at: datetime


class FreescoutConversationLinkMemberUpdate(BaseModel):
    member_id: Optional[str] = None


class FreescoutConversationLinkParcelUpdate(BaseModel):
    parcel_id: Optional[str] = None


class FreescoutAddToTaskBoardRequest(BaseModel):
    list_id: Optional[str] = Field(None, description="Empty/None = board's first list")
    task_id: Optional[str] = Field(None, description="Link to this existing task instead of creating a new one")


# ---------------------------------------------------------------------------
# Purchase Requests
# ---------------------------------------------------------------------------

class PurchaseRequestCreate(BaseModel):
    title: str
    justification: str
    link: Optional[str] = None
    estimated_cost_eur: Optional[Decimal] = None
    requester_name: Optional[str] = Field(None, description="Only when created for an external person")
    requester_email: Optional[EmailStr] = Field(None, description="Only when created for an external person")
    external_contact_id: Optional[str] = Field(None, description="Supplier from the external contacts module")


class PurchaseRequestUpdate(BaseModel):
    """Issue #508: full replacement of the content fields (supplier has its own setting)."""
    title: str
    justification: str
    link: Optional[str] = None
    estimated_cost_eur: Optional[Decimal] = None


class PurchaseRequestRejectRequest(BaseModel):
    rejection_reason: str


class PurchaseRequestApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    user_id: str
    approved_at: datetime


class PurchaseRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    justification: str
    link: Optional[str] = None
    estimated_cost_eur: Optional[Decimal] = None
    status: str
    requested_by_id: Optional[str] = None
    requester_name: Optional[str] = None
    requester_email: Optional[str] = None
    created_by_id: Optional[str] = None
    confirmed_by_requester: bool
    rejection_reason: Optional[str] = None
    rejected_by_id: Optional[str] = None
    rejected_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    withdrawn_by_id: Optional[str] = None
    withdrawn_at: Optional[datetime] = None
    external_contact_id: Optional[str] = None
    created_at: datetime


class PurchaseRequestDetailOut(PurchaseRequestOut):
    approvals: List[PurchaseRequestApprovalOut] = []


class PurchaseRequestCommentCreate(BaseModel):
    content: str


class PurchaseRequestCommentOut(BaseModel):
    """A comment in a purchase request's discussion (issue #249)."""
    model_config = ConfigDict(from_attributes=True)
    id: str
    purchase_request_id: str
    content: str
    created_by_id: Optional[str] = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Public signup API (see app/routers/api_public.py) -- deliberately its own
# small schema set, independent from WorkSessionOut/ParcelOut above: this is
# an external, CMS-agnostic contract, so it should keep changing on its own
# terms rather than accidentally following internal-API refactors.
# ---------------------------------------------------------------------------

class PublicWorkSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    date: date
    time_from: Optional[str] = None
    time_until: Optional[str] = None
    spots_left: Optional[int] = Field(None, description="null = no capacity limit")


class PublicParcelOut(BaseModel):
    """No 'id' field, deliberately: this is the unauthenticated public
    signup endpoint, matched by plot_number string (see
    PublicSignupCreate) -- the reference WordPress connector never uses
    the parcel's internal UUID, so there's no reason to hand it to every
    unauthenticated caller (flagged by an external pentest as IDOR
    reconnaissance value)."""
    model_config = ConfigDict(from_attributes=True)
    plot_number: str


class PublicSignupCreate(BaseModel):
    parcel_number: str = Field(..., description="Plot number, e.g. 'G042', as shown on the parcel dropdown")
    name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[EmailStr] = None
    remarks: Optional[str] = None
    session_ids: List[str] = Field(..., min_length=1, description="One or more work session IDs from the upcoming-sessions listing")
    # Honeypot: real visitors never see or fill this field (hidden via CSS
    # in the reference WordPress connector). Left non-empty by simple bots
    # that fill in every field they find. Not documented in the public API
    # docs' example payload on purpose.
    website: Optional[str] = Field(None, description="Leave empty")
    # ALTCHA solution from the website's widget (ADR 0089/0090) -- only
    # checked while "Require ALTCHA" is on, then on every path alike.
    altcha: Optional[str] = Field(None, description="ALTCHA widget solution (base64), required while the installation requires ALTCHA")

    @field_validator("name", "phone", "email", "remarks", "website", "altcha", mode="before")
    @classmethod
    def blank_to_none(cls, value):
        # HTML forms send empty optional fields as "", not absent -- most
        # visibly a problem for `email`, where EmailStr rejects "" outright
        # (a real bug hit via the WordPress connector: an untouched email
        # field caused a 422 on every submission). Treating blank strings
        # as "not provided" here fixes it for every connector, not just
        # that one.
        if isinstance(value, str) and value.strip() == "":
            return None
        return value


class PublicSignupSessionResult(BaseModel):
    session_id: str
    accepted: bool
    reason: Optional[str] = Field(None, description="Set when accepted=false, e.g. session full")
    code: Optional[str] = Field(None, description="Machine-readable reason, e.g. session_full -- same codes as the plain-HTML forms' redirect fragment")


class PublicSignupResult(BaseModel):
    results: List[PublicSignupSessionResult]


class PublicContactCreate(BaseModel):
    name: str = Field(..., min_length=1)
    email: EmailStr
    message: str = Field(..., min_length=1)
    consent: bool = Field(..., description="Must be true -- data-protection consent given at submission")
    # Honeypot, same convention as PublicSignupCreate.website above.
    website: Optional[str] = Field(None, description="Leave empty")
    altcha: Optional[str] = Field(None, description="ALTCHA widget solution (base64), required while the installation requires ALTCHA")

    @field_validator("website", "altcha", mode="before")
    @classmethod
    def blank_to_none(cls, value):
        if isinstance(value, str) and value.strip() == "":
            return None
        return value


class PublicContactResult(BaseModel):
    accepted: bool
    reason: Optional[str] = Field(None, description="Set when accepted=false, e.g. missing consent")
    code: Optional[str] = Field(None, description="Machine-readable reason, e.g. consent_missing -- same codes as the plain-HTML forms' redirect fragment")


class PublicApplicantCreate(BaseModel):
    """An application for a free garden plot (docs/module-applicants.md).
    Only the email address is required; same form contract as the
    contact form otherwise (consent, honeypot, ALTCHA -- ADR 0090)."""
    email: EmailStr
    first_name: Optional[str] = Field(None, max_length=100)
    last_name: Optional[str] = Field(None, max_length=100)
    phone: Optional[str] = Field(None, max_length=50)
    message: Optional[str] = None
    consent: bool = Field(..., description="Must be true -- data-protection consent given at submission")
    website: Optional[str] = Field(None, description="Leave empty")
    altcha: Optional[str] = Field(None, description="ALTCHA widget solution (base64), required while the installation requires ALTCHA")

    @field_validator("first_name", "last_name", "phone", "message", "website", "altcha", mode="before")
    @classmethod
    def blank_to_none(cls, value):
        if isinstance(value, str) and value.strip() == "":
            return None
        return value


class PublicApplicantResult(BaseModel):
    accepted: bool
    reason: Optional[str] = Field(None, description="Set when accepted=false, e.g. missing consent")
    code: Optional[str] = Field(None, description="Machine-readable reason, e.g. consent_missing -- same codes as the plain-HTML forms' redirect fragment")


# ---------------------------------------------------------------------------
# Applicants (board side, docs/module-applicants.md)
# ---------------------------------------------------------------------------

class ApplicantCreate(BaseModel):
    """Entered by the board, e.g. after a phone call -- source MANUAL."""
    email: EmailStr
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    message: Optional[str] = None
    board_note: Optional[str] = None
    # Defaults to now; set it when entering an older application from a
    # paper waiting list (issue #240). Not in the future.
    applied_at: Optional[datetime] = None


class ApplicantUpdate(BaseModel):
    """Only the fields present in the request body are changed."""
    email: Optional[EmailStr] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    message: Optional[str] = None
    board_note: Optional[str] = None
    status: Optional[ApplicantStatus] = None
    applied_at: Optional[datetime] = None


class ApplicantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    message: Optional[str] = None
    status: ApplicantStatus
    source: ApplicantSource
    board_note: Optional[str] = None
    consent_at: Optional[datetime] = None
    applied_at: datetime
    status_changed_at: Optional[datetime] = None
    updated_at: datetime


class ApplicantContact(BaseModel):
    """Emails a NEW applicant and sets the status to CONTACTED (issue
    #267). Without `body`, the club's boilerplate (Admin settings ->
    Applicants, or the built-in text) is sent, {name}/{club} filled in."""
    body: Optional[str] = Field(None, max_length=20000)


class ApplicantParcelHandover(BaseModel):
    """Hands a TERMINATED parcel over to this applicant (and optional
    co-applicants) -- ADR 0101."""
    parcel_id: str
    # Defaults to today. Old tenancies end and new ones start on this day.
    handover_date: Optional[date] = None
    co_applicant_ids: List[str] = []
    # The new tenants' cloud folder (ADR 0102) -- needs full access and the
    # cloud_storage module. The old folder is retired either way.
    new_folder_path: Optional[str] = None


class ApplicantParcelHandoverOut(BaseModel):
    parcel_id: str
    # The parcel's new tenants -- newly created or reused (matched by email) members.
    member_ids: List[str]
    # Old tenants whose tenancy ended, and those of them whose membership ended too.
    former_tenant_member_ids: List[str]
    membership_ended_member_ids: List[str]


# ---------------------------------------------------------------------------
# Inventory
# ---------------------------------------------------------------------------

class InventoryCategoryBase(BaseModel):
    name: str
    description: Optional[str] = None


class InventoryCategoryCreate(InventoryCategoryBase):
    pass


class InventoryCategoryOut(InventoryCategoryBase):
    model_config = ConfigDict(from_attributes=True)
    id: str


class InventoryLocationCreate(InventoryCategoryBase):
    pass


class InventoryLocationOut(InventoryCategoryBase):
    model_config = ConfigDict(from_attributes=True)
    id: str


class InventoryItemBase(BaseModel):
    name: str
    description: Optional[str] = None
    category_id: Optional[str] = None
    owner_type: str = Field("CLUB", description="CLUB or MEMBER")
    owner_member_id: Optional[str] = Field(None, description="Required when owner_type = MEMBER")
    location_id: Optional[str] = Field(None, description="A storage location from /api/v1/inventory/locations")
    purchase_date: Optional[date] = None
    purchase_price: Optional[Decimal] = None
    current_value: Optional[Decimal] = None
    current_value_updated_at: Optional[date] = None
    replacement_cost: Optional[Decimal] = None
    useful_life_years: Optional[int] = Field(None, description="Straight-line depreciation period in years (1-200)")
    quantity_total: int = 1
    is_borrowable: bool = False
    default_loan_fee: Optional[Decimal] = None
    notes: Optional[str] = None


class InventoryItemCreate(InventoryItemBase):
    pass


class InventoryItemUpdate(InventoryItemBase):
    pass


class InventoryItemOut(InventoryItemBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    retired_at: Optional[datetime] = None
    # Per piece, calculated from useful_life_years with the club's depreciation method; null without one.
    annual_depreciation: Optional[Decimal] = None
    accumulated_depreciation: Optional[Decimal] = None
    book_value: Optional[Decimal] = None
    quantity_on_loan: int
    available_quantity: int
    created_at: datetime
    updated_at: datetime


class ItemLoanCreate(BaseModel):
    member_id: str
    quantity: int = 1
    borrowed_date: date
    fee_charged: Optional[Decimal] = None
    note: Optional[str] = None


class ItemLoanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    item_id: str
    member_id: str
    quantity: int
    borrowed_date: date
    returned_date: Optional[date] = None
    fee_charged: Optional[Decimal] = None
    note: Optional[str] = None
    created_at: datetime


class ItemLoanReturn(BaseModel):
    returned_date: Optional[date] = Field(None, description="Defaults to today if not given")


# ---------------------------------------------------------------------------
# Task board (kanban) -- deliberately prefixed KanbanTask*, not Task*: the
# work-hours module above already defines Task{Base,Create,Update,Out} for
# WorkTask, and Python would silently let this section's classes shadow
# those (same names, later definition wins) instead of raising an error.
# ---------------------------------------------------------------------------

class KanbanTaskBase(BaseModel):
    title: str = Field(..., max_length=255)
    description: Optional[str] = None
    due_date: Optional[date] = None
    priority: Optional[TaskPriority] = None
    tags: List[str] = Field(
        default_factory=list,
        description="Names of predefined tags (GET /api/v1/tasks/tags), matched ignoring case. "
                    "An unknown name is a 400 -- create the tag first.",
    )
    assigned_to_ids: List[str] = Field(default_factory=list)


class KanbanTaskCreate(KanbanTaskBase):
    list_id: Optional[str] = Field(None, description="Defaults to the first list on the board")


class KanbanTaskUpdate(BaseModel):
    title: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    due_date: Optional[date] = None
    priority: Optional[TaskPriority] = None
    tags: Optional[List[str]] = Field(
        None, description="Names of predefined tags; replaces the card's tags. An unknown name is a 400.",
    )
    assigned_to_ids: Optional[List[str]] = None
    completed: Optional[bool] = Field(
        None, description="Mark the task done (true) or not done (false), in any list"
    )


class KanbanTaskMove(BaseModel):
    list_id: str
    position: int = Field(..., ge=0, description="Target index within the list (0-based)")


class KanbanTaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    description: Optional[str] = None
    list_id: str
    position: int
    due_date: Optional[date] = None
    priority: Optional[TaskPriority] = None
    tags: List[str] = Field(default_factory=list, description="Tag names")
    assigned_to_ids: List[str] = Field(default_factory=list)
    completed_at: Optional[datetime] = None
    created_by_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime


    @field_validator("tags", mode="before")
    @classmethod
    def _tag_names(cls, value):
        # Task.tags holds TaskTag rows since issue #259; the API keeps
        # returning plain names, so responses didn't change shape.
        return [getattr(tag, "name", tag) for tag in (value or [])]


def _check_tag_color(value):
    if value is not None and value not in TASK_TAG_COLORS:
        raise ValueError(f"color must be one of: {', '.join(TASK_TAG_COLORS)}")
    return value


class KanbanTaskTagCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    color: str = Field(TASK_TAG_DEFAULT_COLOR, description=f"One of: {', '.join(TASK_TAG_COLORS)}")

    check_color = field_validator("color")(_check_tag_color)


class KanbanTaskTagUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    color: Optional[str] = Field(None, description=f"One of: {', '.join(TASK_TAG_COLORS)}")

    check_color = field_validator("color")(_check_tag_color)


class KanbanTaskTagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    color: str


class KanbanTaskListCreate(BaseModel):
    name: str = Field(..., max_length=100)
    is_done_list: bool = False


class KanbanTaskListUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    is_done_list: Optional[bool] = Field(
        None, description="Cards moved into a done list are marked done; flagging marks the cards already in it done"
    )


class KanbanTaskListMove(BaseModel):
    position: int = Field(..., ge=0, description="Target index among all lists (0-based)")


class KanbanTaskListOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    position: int
    is_done_list: bool = False
    created_at: datetime


class KanbanTaskCommentCreate(BaseModel):
    content: str = Field(..., min_length=1)


class KanbanTaskCommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    task_id: str
    content: str
    created_by_id: Optional[str] = None
    created_at: datetime


# ---------------------------------------------------------------------------
# "One dropdown, one provider at a time" integrations (website ADR 0104,
# cloud storage ADR 0106) -- app/provider_registry.py
# ---------------------------------------------------------------------------

class ProviderFieldOut(BaseModel):
    key: str
    kind: str
    required: bool
    default: str = ""
    label: str


class ReportSeriesOut(BaseModel):
    key: str
    values: List[float]


class ReportOut(BaseModel):
    """One figure of the reporting module (issue #264, app/reporting.py)."""
    key: str
    chart: str
    labels: List[str]
    categorical: bool
    series: List[ReportSeriesOut]
    note_key: Optional[str] = None
    note_params: Dict[str, object] = {}


class ReportingOut(BaseModel):
    reports: List[ReportOut]


class ProviderTypeOut(BaseModel):
    type: str
    name: str
    description: str
    fields: List[ProviderFieldOut]


class ProviderSettingsOut(BaseModel):
    """Secrets are never returned: a secret field shows up in
    `secrets_set` (true/false) instead of `values`."""
    active: Optional[str] = None
    values: Dict[str, Dict[str, Optional[str]]]
    secrets_set: Dict[str, Dict[str, bool]]


class ProviderSettingsUpdate(BaseModel):
    """Sets the active provider (null = none) and its non-secret fields.
    Secrets (passwords, keys) can only be entered on Admin ->
    Integrations, same rule as /api/v1/club-settings."""
    active: Optional[str] = None
    values: Dict[str, Optional[str]] = Field(default_factory=dict)


class ProviderTestResult(BaseModel):
    ok: bool
    message: str = ""


class WebsiteDraftOut(BaseModel):
    status: str
    external_id: Optional[str] = None
    external_reference: Optional[str] = None
    error_message: Optional[str] = None


# ---------------------------------------------------------------------------
# Email log (issue #270, ADR 0120)
# ---------------------------------------------------------------------------

class EmailLogOut(BaseModel):
    """One outgoing email and the SMTP result. SENT = accepted by the
    mail server, not necessarily delivered."""
    model_config = ConfigDict(from_attributes=True)
    id: str
    sent_at: datetime
    recipient: str
    subject: str
    status: str
    error: Optional[str] = None
    attachment_count: int

    @field_validator("status", mode="before")
    @classmethod
    def _status_name(cls, value):
        return getattr(value, "name", value)


class EmailLogPage(BaseModel):
    total: int
    items: List[EmailLogOut]


# ---------------------------------------------------------------------------
# Notes and club taxonomy (issue #286, ADR 0122/0123)
# ---------------------------------------------------------------------------

class TaxonomyTermOut(BaseModel):
    """A category or a tag of the club taxonomy."""
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    translations: Optional[Dict[str, str]] = None


class TaxonomyTermCreate(BaseModel):
    name: str = Field(..., max_length=100)


class NoteBase(BaseModel):
    title: str = Field(..., max_length=255)
    note_date: date
    category_id: Optional[str] = None
    body_markdown: str = ""
    # The web page the note is about (a bookmark, issue #305). http(s) only.
    source_url: Optional[str] = Field(None, max_length=2048)


class NoteCreate(NoteBase):
    tag_ids: List[str] = []
    # Tag names: an existing tag (in any language) is reused, a new one created.
    new_tags: List[str] = []


class NoteUpdate(NoteCreate):
    # The note's cloud_hash as last read. If the cloud file changed since,
    # the save is refused with 409 and nothing is overwritten (ADR 0123).
    # Omitted: compared against what Parcella last synced.
    base_hash: Optional[str] = None


class NoteOut(NoteBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    category: Optional[TaxonomyTermOut] = None
    tags: List[TaxonomyTermOut] = []
    created_at: datetime
    updated_at: datetime
    cloud_filename: Optional[str] = None
    cloud_hash: Optional[str] = None


# ---------------------------------------------------------------------------
# Processes (issue #331, ADR 0136, docs/module-processes.md)
# ---------------------------------------------------------------------------

class ProcessTemplateFieldOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    position: int
    label: str
    help_text: Optional[str] = None
    kind: str
    required: bool
    options: Optional[List[str]] = None
    # CHECKBOX: ticked when this signature document is signed (ADR 0149).
    signature_document_id: Optional[str] = None


class ProcessTemplateStageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    position: int
    name: str
    description: Optional[str] = None
    fields: List[ProcessTemplateFieldOut] = []


class ProcessTemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    description: Optional[str] = None
    subject_kind: str
    is_active: bool
    stages: List[ProcessTemplateStageOut] = []


class ProcessFileOut(BaseModel):
    """Metadata only -- the content is behind the web download route."""
    model_config = ConfigDict(from_attributes=True)
    id: str
    original_name: str
    content_type: str
    size: int
    storage: str
    created_at: datetime


class ProcessFieldOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    position: int
    label: str
    help_text: Optional[str] = None
    kind: str
    required: bool
    options: Optional[List[str]] = None
    signature_document_id: Optional[str] = None
    filled: bool = False
    value_text: Optional[str] = None
    value_number: Optional[Decimal] = None
    value_date: Optional[date] = None
    value_bool: Optional[bool] = None
    value_member_id: Optional[str] = None
    value_applicant_id: Optional[str] = None
    value_parcel_id: Optional[str] = None
    display_value: str = ""
    files: List[ProcessFileOut] = []
    updated_at: Optional[datetime] = None


class ProcessStageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    position: int
    name: str
    description: Optional[str] = None
    completed_at: Optional[datetime] = None
    fields: List[ProcessFieldOut] = []


class ProcessEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    kind: str
    stage_name: Optional[str] = None
    note: Optional[str] = None
    created_at: datetime
    user_id: Optional[str] = None


class ProcessOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    template_id: Optional[str] = None
    template_name: str
    title: str
    subject_kind: str
    parcel_id: Optional[str] = None
    member_id: Optional[str] = None
    applicant_id: Optional[str] = None
    status: str
    current_position: int
    abort_reason: Optional[str] = None
    closed_at: Optional[datetime] = None
    created_at: datetime


class ProcessDetailOut(ProcessOut):
    stages: List[ProcessStageOut] = []
    events: List[ProcessEventOut] = []


class ProcessStart(BaseModel):
    template_id: str
    title: Optional[str] = Field(None, max_length=200)
    subject_id: Optional[str] = Field(None, description="Plot, member or applicant id, as the template's subject_kind asks")


class ProcessFieldUpdate(BaseModel):
    value: Optional[str | bool | int | float] = Field(
        None, description="Text, number (comma or point), ISO date, true/false, a choice, or a member/applicant/plot id",
    )


class ProcessBack(BaseModel):
    to_position: int
    reason: str = Field(..., min_length=1, max_length=4000)


class ProcessAbort(BaseModel):
    reason: str = Field(..., min_length=1, max_length=4000)


# ---------------------------------------------------------------------------
# Signatures (issue #282, ADR 0149) -- read-only: documents are set up and
# sent from the web UI, where the signing service's templates are picked.
# ---------------------------------------------------------------------------

class SignatureDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    provider: str
    template_id: str
    audience: str
    field_map: Dict[str, str]
    sets_email_consent: bool
    archived_at: Optional[datetime] = None


class SignatureReturnedValue(BaseModel):
    field: str
    value: Optional[str] = None
    source: Optional[str] = None


class SignatureRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    document_id: str
    member_id: Optional[str] = None
    applicant_id: Optional[str] = None
    email: str
    status: str
    sent_at: datetime
    completed_at: Optional[datetime] = None
    returned_values: Optional[List[SignatureReturnedValue]] = None
    filing_error: Optional[str] = None


# ---------------------------------------------------------------------------
# Parcel inspections (issue #469, ADR 0154, docs/module-inspections.md)
# ---------------------------------------------------------------------------

class InspectionRoundIn(BaseModel):
    name: str = Field(..., max_length=200)
    planned_on: Optional[date] = None
    notes: Optional[str] = None


class InspectionRoundOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    planned_on: Optional[date] = None
    notes: Optional[str] = None
    closed_at: Optional[datetime] = None
    created_at: datetime


class InspectionIn(BaseModel):
    """`checklist` is {field key: value} as GET /api/v1/custom-fields?target=INSPECTION
    lists them; a RATING takes "RED", "YELLOW" or "GREEN". Leave `overall` out
    to get the worst checklist rating."""
    parcel_id: str
    inspected_on: date
    round_id: Optional[str] = None
    inspectors: Optional[str] = Field(None, max_length=300)
    member_present: Optional[bool] = None
    seen_inside: Optional[bool] = None
    overall: Optional[str] = Field(None, description="RED, YELLOW or GREEN")
    notes: Optional[str] = None
    checklist: Dict[str, object] = {}


class InspectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    parcel_id: str
    round_id: Optional[str] = None
    inspected_on: date
    inspectors: Optional[str] = None
    member_present: Optional[bool] = None
    seen_inside: Optional[bool] = None
    overall: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    checklist: Dict[str, object] = {}

    @field_validator("overall", mode="before")
    @classmethod
    def _enum_name(cls, value):
        return getattr(value, "value", value)
