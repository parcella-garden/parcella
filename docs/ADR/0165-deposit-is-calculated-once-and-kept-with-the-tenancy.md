# The deposit is calculated once and then kept with the tenancy

**Context:** Issue #570. A club takes a deposit per parcel plus surcharges for
a water and an electricity connection, and the lease has to name the amount.

**Decision:**

- **Its own module, `deposits`, off by default**: many clubs take no deposit,
  and hiding it behind empty amounts would be a switch nobody finds. While it
  is off, nothing is shown, recorded or printed; recorded deposits stay, and
  still end with the tenancy.
- **Three club settings** (`deposit_per_parcel`, `deposit_water`,
  `deposit_electricity`), no amounts in code. Without
  them nothing is calculated, and an amount can still be entered by hand.
- **The surcharges follow the parcel's metering points.** One that is switched
  off for now still counts, because the connection is still there; several
  for the same medium count once.
- **The agreed amount is a row in `parcel_deposits`**, not worked out again
  when it is shown. Later rates or connections must not change an existing
  lease. It belongs to the parcel, for all leaseholders together, and ends
  with their tenancy, by the same code as the special agreements (ADR 0164).
- **A handover records the calculated amount**, or the one entered in its
  preview. Before that, a lease sent from the preview prints that amount.
- **For an existing tenancy, `{{deposit}}` prints only a recorded amount.**
  What today's leaseholders once paid is unknown to Parcella, and a contract
  must not contain a guess: without one, the lease isn't sent.

**Rejected:** a special agreement (it is the rule for everybody, not an
exception); an invoice (a deposit is a debt of the club, not income; tracking
the money is issue #571 and extends this row).

**Known limit:** if the rates change between sending the lease from the
preview and the handover, the handover records the new amount. Saving the
amount in the preview fixes it.
