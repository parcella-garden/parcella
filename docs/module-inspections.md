# Parcel inspections

Issue #469, [ADR 0154](./ADR/0154-inspection-checklist-as-custom-fields.md).
Board members check the plots once or more a year against the law and
the club's rules. Toggleable module `inspections`, **on** by default (no
public endpoint); permission module `inspections` (read / write / delete).

## Data model

```
inspection_rounds   name, planned_on, notes, closed_at
inspections         round_id (null = outside any round), parcel_id, inspected_on,
                    inspectors (free text), member_present, seen_inside (bool, null = not recorded),
                    overall RED|YELLOW|GREEN (null), notes, created_by_id
                    unique (round_id, parcel_id)
custom_fields       target INSPECTION = the checklist (kind RATING = traffic light)
custom_field_values inspection_id = a checklist value (cascade on delete)
```

## Key decisions

- **Checklist = custom fields** (ADR 0154): defined in Admin → Custom
  fields → Inspection checklist, entered with the same form card, stored
  and validated by `app/services/custom_fields.py`. Nothing is seeded: the club
  defines every item (see the user docs for which field type fits what).
- **Overall rating** (kermie: "suggested, editable"): stored on the
  inspection. Left empty, it becomes the worst checklist rating
  (`worst_rating`); the form's script pre-selects that value until the
  user picks one by hand. In the API, leaving `overall` out does the same
  (`apply_suggested_overall`, after the checklist is saved by key).
- **Rounds** (kermie: "yes, with rounds"): a plot is checked at most once
  per round. The round page lists ACTIVE plots not yet checked, with a
  "Check now" link that pre-fills round and plot. Common areas and
  terminated plots aren't expected, but can still be checked. Closing a
  round hides it from the form's round choice; only an empty round can be
  deleted (409 otherwise). Deleting a round with inspections isn't
  possible, so `round_id` going to NULL (`SET NULL`) only happens through
  a direct database change.
- **Comparison** (`comparison`): with the same plot's previous inspection
  by date (then by entry time). RATING values give better / worse /
  same; other kinds same / changed; "new" when the previous one had no
  value. The overall rating is the first row.
- Inspection results are board data: no member-facing view, no
  announcement or letter yet.

## Code

- `app/models/inspections.py`, migration `0140_inspections`
- `app/services/inspections.py` -- rounds, save with validation before
  writing, list filter (`filtered_query`, shared with the API),
  round progress, comparison
- `app/routers/inspections.py` -- `/inspections/` list (filters: round,
  plot, date range, overall, one checklist item), `/inspections/rounds`,
  `/inspections/new`, `/inspections/{id}` (+ `/edit`, `/delete`)
- `app/routers/api_inspections.py` -- `/api/v1/inspections` (CRUD,
  checklist by field key) and `/api/v1/inspection-rounds` (list, create,
  delete)
- Templates `app/templates/inspections/`; RATING input and badge macros
  in `_custom_fields.html`; "Last inspection" card on the parcel page
- Tests `tests/test_inspections.py`

## Known gaps

- No note per checklist item (add a text item to the checklist instead),
  no photos.
- No follow-up for red items yet (letter to the member, task card).
- No dashboard stat and no sample data.
- No offline mode for the walk; the pages are responsive, so a phone
  with signal works.
