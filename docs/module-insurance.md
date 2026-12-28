# Module: Insurance (Versicherungen)

Freely configurable insurances per parcel, billed in advance with the
annual invoice. Module flag: `insurance`. The reasons behind the model are
in [ADR 0162](./ADR/0162-configurable-insurances-paid-in-advance.md).

## Data model

```
insurances                  – what the club offers, e.g. "Accident insurance"
insurance_packages          – packages of an insurance; the same row across years
insurance_package_prices    – price from a year on, with its pricing mode
insurance_contracts         – parcel + package, valid_from / valid_until (open = carries on)
insurance_contract_persons  – who is covered: household member or additional person
invoice_line_items.insurance_id / insurance_year – what has been billed
invoice_line_items.insurance_levy_package_id     – instead of insurance_id for a levy share
```

## Rules

- **Price lookup:** `InsurancePackage.price_for(year)` takes the year's
  price, else the latest earlier one. None at all: the contract isn't
  billed, and overview, list and parcel page warn.
- **`InsurancePricingMode`**, set per price:
  - `FIXED_PER_PARCEL`: the amount, once.
  - `FIXED_PER_PERSON`: the amount times everybody covered, one invoice line
    with that quantity.
  - `PER_HOUSEHOLD`: the amount once if at least one household member is
    covered, plus `additional_person_amount_eur` per additional person.
  - `GENERAL_LEVY`: the amount is the club's total. No contracts; every
    leased parcel pays an equal share, rounded to cents (so the sum can
    be off by a few cents, as in the finance module).
- **At most one contract per parcel, insurance and year.**
  `create_contract()` refuses overlaps. `change_contract()` always switches
  on 1 January. A first contract may start on any day.
- **Correcting vs. changing:** `correct_contract()` edits in place, for
  mistakes and for confirming after a change of tenants. Package and start
  date are fixed once billed. `delete_contract()` is only for contracts
  never billed, and lets the one before carry on.
- **Default year** (`default_year()`): the newest year with a price, never a
  past one; next year if there are no prices at all.

All of this lives in `app/services/insurance.py` and raises
`InsuranceError`; HTML shows the message on the page, the API answers 409.
`app/insurance_utils.py` holds the calculation without database access.

## Household detection and coverage

`household_grouping()` groups a parcel's current residents by address; the
largest group is the household, everyone else is "external" (there's no
primary tenant, see
[ADR 0018](./ADR/0018-removed-the-primary-co-tenant-role-distinction.md)).
It only *suggests*: a new contract is seeded with the household, and the
saved ticks are what's billed. Household members are opt-out, others opt-in
([ADR 0078](./ADR/0078-accident-insurance-per-household-member-opt-out.md)),
so a leaser can decline cover for themselves while somebody outside the
household stays insured (issue #204).

`covered_persons()` drops people whose tenancy or membership doesn't reach
into the year, since contracts carry on without anybody opening them.

**"Insured parcels" only counts household cover** (issue #208): a parcel
where only an additional person is covered isn't an insured parcel. Every
count uses `contract_status()["insured"]`.

## Invoicing

`_insurance_due_by_parcel()` in `app/invoice_generation.py`: a run bills
`run.year + 1`, plus `run.year` for contracts that started in it. Years
already on a finalized invoice are skipped. Levies for `run.year + 1` are
added to every billable parcel, whatever the item's scope, unless a
finalized run has already billed them (`billed_levies()`). A levy has no
catch-up: entered after the year's run was finalized, it needs another
run for the same year. See
[Module: Finances](./module-finances.md).

## The parcel list includes terminated parcels

Ending a lease doesn't cancel the external insurance contract (issue #207).
Terminated parcels are always listed. (Until 7.3 one disappeared once
somebody had recorded "no insurance" for the year. Contracts carry on now,
so there's no yearly review to record.)

## Known pitfalls

- `contract_status()` reads package prices, persons and the parcel's
  tenancies. Load contracts with `get_contracts()`, which loads them all;
  anything else is a `MissingGreenlet`.
- `get_contracts(refresh=True)` re-reads rows the session already holds.
  It also resets relationships loaded by *other* queries on the same rows,
  so use it after writes, not on pages that show more than contracts.

## REST API

`/api/v1/insurance/`: insurances, packages, prices, contracts and
evaluation, with the same `Group`-based permissions as the pages
(`require_api_permission`, ADR 0070). See https://docs.parcella.org/api/.
Changed incompatibly in 7.4.0.
