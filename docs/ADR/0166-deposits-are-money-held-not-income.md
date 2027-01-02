# Deposits are money held for the leaseholders, not income

**Context:** Issue #571. [ADR 0165](./0165-deposit-is-calculated-once-and-kept-with-the-tenancy.md)
fixes the agreed amount. The club also has to ask for the money, know what it
holds, and pay it back. An invoice would count it as income.

**Decision:**

- **`deposit_payments` hang on the deposit**: received, paid back or kept back,
  always a positive amount. Everything else (outstanding, held, status) is
  derived in `DepositState`, nothing is stored twice.
- **Never more out than in.** Paying back, keeping back and deleting a receipt
  are checked against what is held, with the deposit's row locked.
- **Not in the accounting statement, budget or club-wide bookings**, but in the
  bookings of the account it went through, which has to match the bank.
- **Bank matching** offers deposits next to invoices, for the exact amount.
  The payment reference ("Deposit plot 12") or a name preselects one. Money out
  is only matched to a deposit that has an end.
- **Money kept back isn't turned into income by itself.** Parcella can't know
  what it was for. The treasurer records it as a payment on the open invoice.
- **Payments need the `finances` permission, not the finances module.** The
  agreed amount stays visible to everyone who may see the parcel. A club
  without the finances module can still use the list and the card.
- **A deposit that ended with no payment recorded stays in the list.** The club
  may owe it. Setting the amount to 0 says it was never paid.
- **The payment request is a letter** (PDF), one copy per address, without an
  invoice number.

**Rejected:** an invoice with a special category (numbers, reminders and the
statement would all need exceptions); a received/paid-back date on the deposit
(no partial payments, no link to an account).

**Known limits:** Parcella doesn't email the request and it names no deadline.
Before a handover there are no leaseholders to address it to. If one person
stays on through a handover, the deposit has to be rebooked by hand.
