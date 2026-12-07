# The inspection checklist is a third custom-field target

**Context:** Issue #469 adds parcel inspections: board members walk the
plots once or more a year and check them against the law and the club's
rules. What exactly they check differs from club to club (cultivated
area, neophytes and conifers, number of buildings, hedges and fences,
...), and kermie wanted the checklist configurable "in a product, not a
project", with a red/yellow/green rating per item that can be filtered.

Issue #443 (ADR 0147) already built everything a configurable list of
fields needs: an admin editor with ordering, archiving and deleting,
typed values with validation, the form and detail cards, a list filter,
change history and the REST API by field key. It only knew two owners,
members and parcels.

**Decision:**

- The checklist is custom fields with a **third target, `INSPECTION`**.
  `custom_field_values` gets an `inspection_id` column, and the check
  constraint becomes "exactly one of member, parcel, inspection"
  (`num_nonnulls(...) = 1`). The service picks the owner column from a
  dict, so a fourth target is one line there plus a column.
- A **new field kind, `RATING`**: a traffic light stored in
  `value_text` as `RED`, `YELLOW` or `GREEN`. It's available for every
  target (a parcel rating is just as plausible); the list filter's exact
  match (`=RED`) needed no new code.
- The inspection's own fixed fields (plot, date, round, who checked,
  member present, seen from the inside, overall rating, notes) are
  ordinary columns on `inspections`. They are the same in every club,
  and the round progress and the comparison read them directly.
- The **overall rating** is stored, not computed: left empty it becomes
  the worst checklist rating, but the board can overrule it. Filtering
  by it is then a plain column match.
- **Nothing is seeded** (kermie, after the first smoke test: "let me
  define these by myself"). The club builds its checklist in Admin →
  Custom fields → Inspection checklist, from the existing field types:
  a traffic light for graded items (the overall rating follows the
  worst one), a Choice "yes / no" for a finding where "not checked"
  (empty) must differ from "no", a Group for "pool exists → too large".
  That tab only shows while the inspections module is on.

**Rejected:** separate `inspection_items` / `inspection_values` tables.
They would have been a second field editor, second validation and
second API for the same idea, drifting apart from the first.

**Consequences:** anything that loops over all custom-field targets now
sees the inspection checklist too (the admin tabs, `GET
/api/v1/custom-fields?target=INSPECTION`); the members' and parcels'
CSV import/export and filters stay per target and are unaffected. The
history entries of checklist values use entity type `Inspection`.
