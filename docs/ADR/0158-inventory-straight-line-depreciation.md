# Inventory: straight-line depreciation, law-agnostic

**Context:** issue #504. The inventory's current value was typed by hand
only; the module doc said "no depreciation formula, by design" because a
formula needs a useful life per item, and a number that only looks
precise isn't honest. kermie wants a useful life per item (fence panels
50 years, machines 8 or 10) and the current value written down from it,
still with the option to type a value over it. Parcella is used in more
than one country, so the result must not hard-code one tax law.

**Decision:** this reverses the module doc's "manual only".

- `inventory_items.useful_life_years` (1-200, optional) is the only new
  column. Depreciation is **calculated on read**, never stored: no
  yearly job, nothing to get out of step when a price or date is
  corrected.
- Straight-line: purchase price ÷ useful life per year, per piece like
  every other amount; totals × quantity. Written off at most the
  purchase price (book value never below 0; no residual value).
- The current value shown and summed in the list is the typed
  `current_value` if there is one, otherwise the calculated book value.
  Values typed before this change stay as overrides.
- **How the year of purchase counts is one club setting**
  (`inventory_depreciation_method`, Admin → Settings → Inventory), not
  a per-item choice -- one accounting rule per club:
  - `monthly` (default): pro rata by month, the month of purchase in full
    (e.g. Germany, §7 EStG);
  - `anniversary`: a year on each anniversary of the purchase date;
  - `calendar_full`: a full year for the year of purchase;
  - `calendar_half`: half a year for the year of purchase (half-year
    convention).
  The current month/calendar year counts as written off.
- API: `useful_life_years` in/out; `annual_depreciation`,
  `accumulated_depreciation` and `book_value` (per piece) are read-only
  output, null without a useful life, price and date.

**Rejected:** declining-balance and other methods (only straight-line
was asked for; a new method is one more branch in
`years_written_off`/`depreciation`); storing yearly depreciation rows (a
booking ledger is the finances module's job, not the asset register's).
