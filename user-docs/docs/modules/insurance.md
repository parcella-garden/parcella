# Insurance

The insurance module keeps track of which insurances each parcel has
with the club -- accident insurance, property insurance or whatever your
club offers -- and bills them **in advance** with the annual invoice. You
set up the insurances and their packages yourself. A parcel's contract
carries on every year until you change or end it.

!!! info "Who can use this"
    Board members and administrators always have full access. Other
    users need a group that grants **Insurance** permissions (see
    [Groups](../administration/groups.md)):

    - **Read** -- see all pages of the module and download the CSV
      export.
    - **Write** -- change insurances, packages, prices and contracts.
    - **Delete** -- delete insurances, packages, prices and contracts
      entered by mistake.

    The module is switched on with **Insurance management** under
    [Turning modules on and off](../administration/modules.md). It is
    on by default.

You find the module in the navigation under **Insurance**, with the
entries **Overview**, **Parcels**, **Configuration** and **Evaluation**.

## How it works

1. Under [Configuration](#configuration) you add your insurances, their
   packages and prices.
2. On each [parcel's insurance page](#parcel-insurance-page) you add a
   contract: a package and a start date. A general levy needs no
   contracts.
3. The annual [invoice run](finances/invoice-runs.md) bills the
   insurance for the **following** year.

**Paid in advance.** The invoice run for 2026 bills water, electricity
and work hours of 2026, but insurance for **2027**. If a parcel's first
contract starts during a year, e.g. in May 2027, that year is added to
the next annual invoice at the full price.

**Changes only on 1 January.** A year that has begun is paid for, so
another package, or no insurance at all, always applies from 1 January.

**New tenants.** A contract belongs to the parcel and carries on when its
tenants change; the former tenant has paid for the whole year. The parcel
is then marked **Please check** until you correct or confirm the contract.

### How the cost is calculated

You choose the **Price calculation** for each package:

| Price calculation | What a parcel pays |
|---|---|
| **Fixed amount per parcel** | The price, once per parcel with this package. |
| **Fixed amount per person** | The price for each person ticked as covered. |
| **Per household, plus additional persons** | The price once, if at least one person of the household is ticked as covered, plus the **Price per additional person** for each ticked person outside the household. |
| **General levy (split evenly across all parcels)** | An equal share of the total you enter. All leased parcels pay it, without contracts. |

**Example:** a couple living at the same address and a co-tenant living
elsewhere are covered. With 20.00 per person they pay 3 × 20.00 =
**60.00**. With 20.00 per household and 8.00 per additional person they pay
20.00 + 1 × 8.00 = **28.00**.

**General levy:** use it if the club has one policy for everybody. With a
total of 500.00 and 100 leased parcels, each pays 5.00. Enter it before you
run the annual invoices: it is billed once a year, with the first run you
finalize.

A person who has left the parcel or the club is no longer counted from
the following year.

### Who counts as the household

Parcella looks at the parcel's current tenants -- people whose tenancy
is current and whose membership hasn't ended or been deleted -- and
compares their addresses (street, postal code and city; capital letters
and extra spaces don't matter).

- The largest group of tenants who share the same address is the
  **household**. If two groups are the same size, the first one found
  wins.
- Everyone else is listed as an **other parcel member** who can be
  insured additionally, at the price per additional person.
- A tenant without any address on file never forms a household with
  anyone, even with another tenant who also has no address.
- A parcel with only one tenant: that person is the household, address
  or not.

!!! tip "Keep addresses consistent"
    "Main Street 5" and "Main St. 5" are different addresses to
    Parcella. If a couple shows up as household plus "other parcel
    member", check the spelling in both member records.

For a new contract, the household is ticked as covered. From then on the
ticks are what counts, not the addresses: a person who moves in later
isn't covered until you tick them.

## Overview

![Overview](../assets/screenshots/insurance/overview.png)

| Field / button | What it does |
|---|---|
| Year selector (top right) | Switches all figures to another year. At first it shows the newest year that has prices, but never a past one. |
| Warning about new tenants | How many parcels are marked **Please check**. **Show** opens the [parcel list](#parcels) with just those. |
| Warning about prices | How many contracts have no price for the year or an earlier one. They aren't billed. |
| One tile per insurance | Number of insured parcels and the sum of their costs, including a general levy. A parcel where only additional persons are covered isn't counted as insured. |
| **Configuration**, **Manage parcels**, **Annual report** | Open the pages described below. |

## Parcels

![Parcels](../assets/screenshots/insurance/parcels-list.png)

**Insurance → Parcels** lists all active parcels with their contracts and
costs in one year. Terminated parcels are listed too, marked
**terminated**, because ending a lease doesn't cancel the insurance
contract by itself.

| Field / column | What it does |
|---|---|
| Year | The year to show. |
| Insurance filter | All parcels, those with or without a certain insurance, or those with a certain package. |
| **Only parcels to check** | Only parcels marked **Please check**. |
| **Parcel** | Plot number, linked to the parcel's insurance page. Click the heading to sort. |
| One column per insurance | The package. "(+1)" is the number of additional persons. A warning sign means the package has no price yet. |
| **Total cost** | The parcel's total for the year. Click the heading to sort. |
| **Sum** | Insured parcels per insurance, and the total cost of the parcels listed. |

## Parcel insurance page

![Parcel insurance page](../assets/screenshots/insurance/detail.png)

One card per insurance, with the parcel's contracts, newest first.
**Previous** and **Next** go through the parcels in the order of their
plot numbers (++ctrl+left++ and ++ctrl+right++).

**Adding a contract:** choose the **Package** and the **Start date**, tick
the covered persons if the package is priced per person, and click **Add
contract**.

| Field / button | What it does |
|---|---|
| **Correct or confirm** | Changes the package, start date or covered persons of the current contract and removes the **Please check** mark. Once a contract is on a finalized invoice, only the persons can be changed. |
| **Change or end** | Another package, or **No insurance (end contract)**, from 1 January of the year you enter. The covered persons are carried over. |
| **Take back the ending** | The ended contract carries on. |
| **Delete (entered by mistake)** | Removes a contract that was never billed. If it replaced another one, that one carries on. |
| **Total {year}** | The parcel's cost for the year, for all insurances. |

## Configuration

![Configuration](../assets/screenshots/insurance/configuration.png)

Add an insurance with **Add insurance**, then its packages with **Add
package**. The tick button in a row saves your changes to it.

| Field / button | What it does |
|---|---|
| Year selector (top right) | The year from which the prices you enter apply. |
| **Package** | The package's name. |
| **Price calculation** | How the price is charged. See [How the cost is calculated](#how-the-cost-is-calculated). |
| **Price from {year}** | What the package costs per year: per parcel, person or household, or the total for a general levy. If the price is from an earlier year, that year is shown below it. |
| **Price per additional person** | Only for **Per household, plus additional persons**. |
| **Sort order** | Lowest first, then by name. |
| Arrow button | Removes the price for this year, so the earlier one applies again. |
| Bin button | Deletes the package or the insurance. Not possible while parcels have contracts for it, including past ones, or once a general levy has been billed. |

!!! tip "Prices for a new year"
    If the insurer changes the prices, select the new year and enter them
    before you run the annual invoices. If nothing changes, you don't
    have to do anything: the last price still applies.

## Annual report

![Annual report](../assets/screenshots/insurance/evaluation.png)

**Insurance → Evaluation** lists every contract of a year with its cost, and
general levies with their total.
Use it to check the totals against the insurer's bill. You can filter by
year, insurance, package, and with or without additional persons.
**Insured parcels** counts each parcel once, however many contracts it
has.

**CSV Export** downloads the list as it is currently filtered, as a
semicolon-separated file with decimal commas.

## Related

- [Parcels](parcels.md) -- tenancies and termination, which decide who
  appears on a parcel's insurance page
- [Members](members.md) -- the addresses used to detect the household
- [Invoice runs](finances/invoice-runs.md) -- billing the insurance
  with the annual invoice
- [Groups](../administration/groups.md) -- giving a treasurer access to
  this module
