# Calendar module

Four separate "calendars" (in the loose sense -- there's no month-grid
view anywhere, deliberately; every one of these is a simple upcoming-
items list, per the original feature request), each with its own ICS
export:

1. **Community calendar** -- member meetings, parcel inspections
   (entered directly), merged with STANDARD-type work sessions (read
   from the existing `work_sessions` table, not duplicated; SPECIAL
   sessions are excluded, see "Key decisions" below). Also has a JSON
   twin of its ICS feed (`/calendar/community.json`) for driving a
   styled widget rather than a calendar-app subscription -- see "REST
   API" below.
2. **Birthdays** -- derived entirely from `Member.date_of_birth`, no
   table of its own.
3. **Council presence** (in the UI "Council Appointments" /
   "Vorstandstermine" since issue #515; code, table and URL keep the old
   name so ICS subscriptions don't break) -- scheduled slots for
   board/council members. More than one person can be added for the
   same slot in one go (issue #197): the "new presence slot" form is a checkbox list,
   not a single-select, and `POST /calendar/council-presence/new`
   accepts `user_ids` (one or more) and inserts one `CouncilPresence`
   row per selected person, all sharing the same date/time/note -- no
   model change needed, since the table was already "one row per
   person per slot" by design. The overview list groups entries under
   one date heading per day (issue #218, Jinja's `groupby` filter over
   the already date-sorted query) instead of repeating the date on
   every row. Rows with the same date and times are shown as one
   appointment, see "One council appointment per slot" below.
4. **Council absence** -- self-reported absence periods for any user
   account, not just the council.

## Data model

```
calendar_events    -- manually-created community calendar entries
                      (member meetings, parcel inspections, "other")
council_presence   -- scheduled on-site slots, one row per person per slot
council_absence    -- self-reported absence periods, one row per period
```

Notably absent: a `birthdays` table. See "Key decisions" below.

## Key decisions

**Work sessions are read directly, never duplicated into
`calendar_events`.** The tempting, obvious design is: whenever a work
session is created, insert a matching row into a generic calendar-events
table, so the community calendar has one uniform source. This was
deliberately rejected -- a copy immediately raises "what happens when
the original changes" (reschedule a work session, and now there are two
places with the date, one of them silently stale). Instead, the
community calendar's list view and its ICS feed both query
`CalendarEvent` and `WorkSession` separately and merge the results at
read time. One extra query, zero sync bugs, by construction.

**Only STANDARD-type work sessions appear on the community
calendar.** `WorkSession.type` (`SessionType.STANDARD` vs `SPECIAL`,
see `app/models/`) already distinguishes a planned, signup-eligible
session from a spontaneous/unplanned one ("paint the garden bench
today"). The community calendar's whole point is helping members plan
ahead, so both the list view
(`app/routers/calendar.py::community_overview`) and the ICS feed
(`app/ics_utils.py::build_community_calendar`) filter to
`type == SessionType.STANDARD` -- a SPECIAL session simply never
appears there, in either place. Both filters need to stay in sync if
this is ever revisited; there's no shared query helper between the two
today since they're otherwise structured quite differently (one
renders a template, one builds an `icalendar.Calendar`).

**Birthdays are not stored anywhere.** A member's birthday calendar
entry is entirely computed from `Member.date_of_birth` each time it's
needed (`app/birthdays.py`). Correcting a birth date on the member
record is instantly reflected everywhere -- there's nothing to keep in
sync, because nothing is duplicated.

**Member tags in the birthday list (issue #271)**: a Tags column with
the same badges as `/members/` (translated names, ADR 0098), each
linking to the member list filtered by that tag. `upcoming_birthdays()`
loads `Member.tags` with `selectinload`, since the relationship can't be
lazy-loaded under asyncio.

**Members who decline presents (issue #269)** show a "No present"
badge in the birthday list's Present column, from
`Member.birthday_present_declined` (see docs/module-members-parcels.md).

**"Round" birthday means a multiple of 10 (30th, 40th, 50th, ...).**
This is `ROUND_BIRTHDAY_INTERVAL` in `app/birthdays.py` -- change that
one constant if your association's convention differs (e.g. also
highlighting 25/75-style anniversaries).

**The print PDF prints what the web list shows (issue #272).**
Issue #99 had made `/calendar/birthdays/pdf` a whole-year calendar
grouped by month, from a separate `birthdays_for_year()` query. #272
replaced that with the same upcoming window as the web page, arranged
by plot; reopened, it made window and order selectable on
`/calendar/birthdays` (GET parameters, no stored setting) and the PDF
button passes both on, so the printout is exactly the filtered list:

- `range` = `month` / `quarter` (default) / `year`: 1, 3 or 12 months
  counted **forward from today**, inclusive (`today + N months - 1
  day`, clamped to short months; `birthday_range_end()` in
  `app/birthdays.py`, windows in `BIRTHDAY_RANGES`). Deliberately not
  calendar periods ("all of December"): a rolling window never leaves
  the rest of the current month uncovered between two printouts, and
  `year` is always every member with a birth date.
- `sort` = `date` (default) / `name` (last, then first name) /
  `plot` (natural plot order, "2" before "10"; on the web page by the
  member's lowest current plot, members without a plot last).
- Unknown values are a 422 (FastAPI `Literal` validation), not a
  silent fallback.

The web page keeps its five columns (date, linked name, turning, tags,
present); plots and contact details are PDF-only, at kermie's request.
Both call `upcoming_birthdays()` (the page with `with_plots=True` when
sorting by plot, the PDF with `with_contact_details=True`).
`birthday_rows()` builds the PDF rows: sorted by plot it delegates to
`birthdays_by_parcel()` -- one row per member and current plot, so a
member holding several plots appears under each, the plot number is
printed once per group, and members without a plot come last under
"No plot"; sorted any other way it's one row per member in the web
list's order, with all current plots joined ("3, 12").

Columns: plot, name, birthday, age being turned (milestones
highlighted), tags (#271), "No present" (#269), postal address,
primary email, primary phone -- A4 landscape (`@page { size: A4
landscape; }` in the document's `extra_css`, overriding the shared
A4 portrait). `birthdays_for_year()` and the `?year=` parameter are
gone. Every database value is `html.escape()`d before it goes into
the WeasyPrint HTML; the #99 version put member names in raw.

**Shares its visual template with every other PDF in the app, via
`app/pdf_chrome.py`.** Requested explicitly: the header/footer chrome
(DIN-style fixed header with the logo at the true page edge and the
club name centered across the full sheet, the same color/font palette,
and a localized "Page X of Y") matches `app/invoice_pdf.py`'s
original look. First implemented as a duplicated copy of that CSS
directly in `birthday_calendar_pdf.py` (matching this codebase's
then-established convention of each PDF generator owning its full CSS
independently) -- then, once asked to apply the same treatment to the
work-session attendee sheet and meeting sign-in sheet too "from now
on," extracted into the shared `app/pdf_chrome.py` module instead (see
docs/ADR/0043), and this file switched to use it rather than keep its
own copy. The footer is the same three-column organization/register-
court/bank layout every other PDF now shows too (docs/ADR/0045) --
built from `app/pdf_chrome.py`'s `OrgFooterContext`/
`load_org_footer_context()`, loaded independently of the finances
module since it's club-identity data, not finances-owned.

**Two different privacy postures for the four ICS feeds, not one.**
This was the single most important design decision in this module, so
it gets its own ADR entry (see Architecture Decisions) -- summary: the
community calendar's feed is fully public and unauthenticated (needed
for the WordPress embed request), while birthdays, council presence,
and council absence all require a secret token, because member birth
dates and staff schedules are meaningfully more sensitive than "there's
a members' meeting on this date."

**One shared secret token for the whole installation, not per-user.**
`get_or_create_ics_token()` in `app/ics_utils.py` generates one token
(stored as the `ics_secret_token` ClubSetting) the first time any
private feed is requested, and every private feed uses the same token.
This is deliberately simple rather than maximally secure -- a small,
trusted club doesn't need per-user revocation, and per-user tokens would
meaningfully complicate both the code and the "here's your calendar
link" UX for very little real benefit at this scale. If per-user tokens
are ever needed (e.g. a much larger association, or wanting to revoke
one person's access without regenerating everyone's link), that's a
contained change scoped to `app/ics_utils.py` and each calendar page's
ICS subscribe dropdown (see "No central hub page" below).

**No member-ability data, again.** Same principle as the work-tasks
feature (see its own ADR entry): nothing here stores or reasons about a
member's health or ability. Council absence is a plain self-reported
date range with an optional free-text note -- the person logging it
decides what, if anything, to explain.

**No central hub page.** `/calendar/` originally rendered an overview
page listing all four calendars with a "View" button and ICS link for
each -- since the nav sidebar already links directly to every
sub-calendar, that page was pure duplication with an extra click in
front of it. Removed in favor of each sub-calendar page showing its
own ICS subscribe link directly (a small dropdown behind an RSS-style
icon in the page's toolbar, using `calendar.hub.ics_public_label` /
`ics_private_label` for the public/private distinction -- those two
translation keys were kept even though the rest of the old hub's keys
were removed, since they're still in active use). `/calendar/` itself
still exists as a plain redirect to `/calendar/community` rather than
disappearing outright, so an old bookmark or link still lands
somewhere useful instead of 404ing.

**Permission split:** creating community calendar entries and council
presence slots needs the `calendar` **write** permission, deleting them
the `calendar` **delete** permission (Admin/Board have both; a group can
grant them to others). These are "official" announcements and internal
coordination. Logging council absence
requires only being logged in at all, matching the explicit request
that "everybody with access to the system" can do this -- and deleting
an absence entry is allowed for the entry's own owner or for Admin/Board
(for cleanup), never for anyone else.

**Logging absence for someone else (issue #216).** Originally
self-only -- the create form had no `user_id` field at all, always the
logged-in user, specifically so "nobody can log an absence on someone
else's behalf." Reopened by #216: the form is now a `user_ids`
checkbox list (same one-row-per-person-per-entry shape council presence
already uses for its multi-select, no model change needed), pre-checked
to just the logged-in user so the original one-click self-log flow is
unchanged by default. Deliberately kept at the *same* permission level
as before (any logged-in user, no Admin/Board gate) rather than
restricting the "for someone else" case to Admin/Board like presence/
community entries -- a small, trusted club doesn't need to gatekeep one
member logging "I'll be away, and so will my co-plot-holder" on a
neighbor's behalf. If that turns out to need tightening later (e.g. one
member logging bogus absence for another), that's a contained change to
`council_absence_create()` in `app/routers/calendar.py`, not a data
model change. Deletion permission is unchanged by this: still owner-or-
Admin/Board, even for an entry someone logged on another user's behalf.

## RFC 5545 detail worth knowing if you touch `app/ics_utils.py`

`DTEND` for an all-day (`VALUE=DATE`) event is **exclusive** per the
spec -- the day itself is not part of the event. `_add_event()` takes an
*inclusive* end day (the last day the event should visibly cover,
matching how a human reads a date range) and adds one day internally
before writing `DTEND`. Get this wrong and multi-day events render one
day short in real calendar apps (Google Calendar, Outlook, Apple
Calendar all follow the spec here) -- easy mistake to reintroduce if
this function gets refactored, so it's called out explicitly in its own
docstring too.

**Timed events (since 3.18.1).** A community-calendar event with a
start time is written as a timed event: `DTSTART;TZID=Europe/Berlin:
20261024T100000` and, with an end time, a `DTEND` that is the real end
(no +1 day -- that rule is only for `VALUE=DATE`). The zone comes from
the club's region setting (`REGION_TIMEZONES` in `app/l10n.py`, one per
supported country), and `build_community_calendar()` adds the matching
`VTIMEZONE` via `cal.add_missing_timezones()`. Up to 3.18.0 the times
were dropped, so every event showed up as all-day in subscribers'
calendar apps although `community.json` had them.

**Work sessions and council presence slots are timed too (issue
#268, 6.2.0).** Both used to write "09:00 - 11:00" into `DESCRIPTION`
and stay all-day, which is what made a council presence slot show up
as an all-day entry. They now go through the same `start_time`/
`end_time`/`tz` path as community events, and the council presence
feed adds its own `VTIMEZONE`. A work session or slot without a time
stays all-day. Council absence is a date range with no times at all,
so it's all-day by nature.

**One council appointment per slot (issues #512, #515).** The table
stays one row per person per slot, but `load_council_appointments()`
(`app/ics_utils.py`) merges every row with the same date, `time_from`
and `time_until` into one appointment, and both the web page and the
ICS feed use it. Four people in one slot used to be four rows and four
calendar entries. Each distinct note is shown once. The feed's title is
"<Council appointment>: Alice, Bob", in the club language like the
calendar name. The UID is built from the slot
(`council-presence-<date>-<from>-<until>@host`), not from a row id, so
adding or removing a person updates the existing entry instead of
leaving a stale one. On the page, the bin posts `whole_slot=1` and
deletes every row of the slot; the small x next to a name deletes only
that person's row. Two separate appointments at exactly the same date
and times can't be told apart and are merged.

## REST API

**No conventional CRUD API for this module**, unlike every other module
in this project (see the API-first ADR entry). A full API for creating
meetings or presence slots is a reasonable follow-up if a real
integration need shows up, but wasn't built speculatively.

**One narrow exception (see [ADR
0073](./ADR/0073-community-calendar-json-endpoint-for-widget-rendering.md)):**
`GET /calendar/community.json`, a read-only JSON twin of
`/calendar/community.ics` -- same data (CalendarEvent rows plus
STANDARD work sessions), same public/unauthenticated posture, just JSON
instead of iCalendar. This exists specifically to drive the
`parcella-connector` WordPress plugin's `[parcella_calendar]` shortcode
(`integrations/wordpress/parcella-connector/includes/modules/calendar.php`),
which renders a styled HTML list matching the surrounding page/widget --
something a generic ICS-consuming calendar widget can't do. This is
*not* a reversal of the "ICS is the integration surface" reasoning
above for the module as a whole: it's one additional read-only endpoint
for one specific rendering need, not a general JSON API for the
calendar module. Write operations (creating meetings, presence slots,
etc.) still have no API and still aren't planned speculatively.

## Known pitfalls

- The first version of `build_council_presence_calendar()` and
  `build_council_absence_calendar()` accessed `entry.user` without
  eager-loading it via `selectinload` -- the exact async SQLAlchemy
  lazy-loading pitfall this project has hit before (see the dedicated
  ADR entry on this). Caught before shipping by testing the actual ICS
  output, not just the function in isolation.
- The first version of all four `build_*_calendar()` functions queried
  *every* row ever created, with no date filter -- meaning the ICS
  feeds would have grown forever, including years of past meetings,
  diverging from what the list-view pages already correctly showed
  (upcoming only). Fixed to filter consistently with their list views.

## Custom calendars and resources (issues #314 and #527, ADR 0131 and 0160)

- **Sidebar:** Resources, then every active custom calendar the user may
  see (`load_nav_calendars()` in `app/nav_counts.py`).
- **Manage calendars** (`/calendar/custom`): administrators
  (`require_system_admin`) create calendars there (name, colour,
  description, "board only") and edit, archive or delete them. Each one has a page at `/calendar/custom/{id}` with
  the same entry form as the community calendar, and a private ICS feed
  at `/calendar/custom/{id}/feed.ics?token=...` with the calendar's
  *own* secret (`feed_token`, not the shared ICS token). The secret is
  rotated when "board only" changes or on request. Entries are `CalendarEvent` rows with `calendar_id` set.
- **Keep the community calendar to `calendar_id IS NULL`.** Its page,
  the public `community.ics`/`community.json` and its delete route all
  filter on it. Any new community query must do the same, or private
  entries end up on the public website.
- **Board-only** calendars answer 404 to everyone else.
- **Archived** calendars keep their entries but take no new ones (409),
  and their feed is gone.
- **Deleting** removes the calendar and all its entries. Never use
  `db.delete(calendar)`: it would set the entries' `calendar_id` to
  `NULL` and so publish them on the community calendar. Links to its
  entries on task cards then lead to a 404.
- **Resources** (`/calendar/resources`):
  club-owned, borrowable, non-retired items with their open loans. It's
  read-only and has no time grid, because loans have no planned period.
  It needs the inventory module and inventory read permission on top of
  calendar read.
