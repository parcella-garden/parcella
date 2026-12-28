# Configurable insurances with continuing contracts, paid in advance

**Context:** issue #542. The module knew two built-in insurances
(property, accident), held one record per parcel *and year*, and an
invoice run billed the insurance of its own year. But the annual invoice
looks back for usage and work hours and ahead for insurance: the run for
2026, sent in early 2027, has to bill insurance for 2027. And every
January all parcels started without insurance.

**Decision:**

- **`Insurance` → `InsurancePackage` → `InsurancePackagePrice`** replace
  the hardcoded types. A package stays the same row across years; only its
  price has a year and applies until a later one exists. So a year without
  a change needs no work.
- **No insurance "type", but a `pricing_mode` on the price:** per parcel, per
  person, per household plus additional persons, or general levy. It sits
  on the price, not the package, so changing it for a new year doesn't
  change earlier years. Covered persons follow ADR 0078 (household
  opt-out, others opt-in).
- **A general levy has no contracts.** `amount_eur` is the total, split
  evenly across every parcel that gets billed, like
  `InvoicePricingMode.GENERAL_LEVY` in the finance module. A contract can't
  cover a year in which its package is a levy
  (`_check_no_levy_contracts()`). It's billed once per year, by the first
  finalized run: a later run would collect more than the total.
- **`InsuranceContract` carries on** from `valid_from` until `valid_until`.
  Changing the package closes the row on 31 December and opens a new one
  on 1 January (ADR 0005). Never within a year: that year is paid for.
- **A run bills `run.year + 1`.** `run.year` keeps meaning "the year of the
  usage", which water, electricity and work hours depend on.
- **Catch-up:** a contract that started in `run.year` was missed by the run
  before, so that year is added at the full price. Only if *any* insurance
  was billed in advance for `run.year`; otherwise the club's first run
  would charge a year that was paid outside Parcella.
- **`InvoiceLineItem.insurance_id` / `insurance_year`** record what was
  billed. They prevent billing a year twice (a second run only picks up
  what's missing) and lock package and start date of a billed contract.
- **The contract belongs to the parcel, not to the tenant.** Ending a lease
  doesn't cancel the external contract (issue #207), and the former tenant
  paid the whole year. A tenant entered after `reviewed_at` puts the
  "please check" mark on the contract until somebody saves it.
- **Covered persons are filtered by tenancy at calculation time**
  (`covered_persons()`). ADR 0078 relied on fresh rows every year; a
  contract that carries on would otherwise bill people who have left.

**Migration 0149 deletes all insurance data** (kermie's decision): the old
yearly records don't say when a contract started or whether it continues.
Finalized invoices keep their lines.

**Rejected:**

- *A "copy from previous year" button* over yearly records. Forgetting it
  would silently bill nobody.
- *Switching within a year, pro-rata prices, refunds.* The club's insurer
  doesn't allow it. Another club may need it one day.
- *Billing by the run's issue date.* A run issued on 30 December would bill
  a different year than one issued on 2 January.

**Known gap:** the catch-up goes to whoever holds the parcel when the run is
finalized. Somebody who joins and leaves within one year isn't billed for it.
