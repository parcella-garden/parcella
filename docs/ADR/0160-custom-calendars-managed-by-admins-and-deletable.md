# Custom calendars: in the sidebar, managed by administrators, deletable

**Context:** issue #527. Custom calendars (ADR 0131) sat one level down
under "My calendars", the board could create and edit them, and they
could only be archived. kermie wants them next to the built-in calendars,
in the hands of administrators only ("everything else leads to chaos and
misunderstandings"), and deletable for good.

**Decision:**

- **The sidebar lists every active custom calendar** the user may see,
  after the built-in ones. Resources comes first among them. It isn't a
  `CustomCalendar` row, so it can't be archived or deleted, and it keeps
  its own gate: inventory module on and inventory read permission,
  because it shows who borrowed what. `load_nav_calendars()` runs once
  per page request; board-only calendars are filtered there as well.
- **`/calendar/custom` ("Manage calendars") and create, edit, archive and
  delete need `require_system_admin`**, no longer full access. This
  replaces that rule of ADR 0131. Entries are unchanged: they need the
  calendar module's write/delete permission.
- **Delete forever** removes the calendar and all its entries, active or
  archived, after a confirmation with its name and number of entries.
  This is a deliberate exception to ADR 0005. Archiving stays.
  - **The sharp edge:** `db.delete(calendar)` would make SQLAlchemy set
    the entries' `calendar_id` to `NULL`, and `NULL` means "community
    calendar", so private entries would land in the *public* feed. The
    route issues two plain `DELETE`s instead, entries first. The foreign
    key stays `RESTRICT`, so a forgotten entry fails instead of leaking.

**Rejected:** typing the calendar's name to confirm. The dialog already
names it and says how many entries go with it.
