# Deposits

A deposit is money the club keeps for its leaseholders and pays back after
the tenancy. It isn't income, so Parcella keeps it apart from invoices: it
doesn't appear in the accounting statement or under all bookings.

!!! info "Who can use this"
    - Only available while the module **Deposits** is switched on, see
      [Turning modules on and off](../../administration/modules.md). The
      module **Finances** isn't required.
    - You need a permission for **Finances**: **read** to see payments and the
      list, **write** to record payments, **delete** to delete them.

How the amount is agreed is described under
[Deposit](../parcels.md#deposit) on the plot.

## List of deposits {#list-of-deposits}

![Deposits, filtered to all open ones](../../assets/screenshots/finances/deposits.png)

**Finances > Deposits** shows three totals: **Deposits held**, **Still to be
paid by leaseholders** and **To be paid back**. Below them is every deposit that
isn't settled yet. Choose another **Status** to see others:

| Status | Meaning |
|---|---|
| **Not paid yet** / **Partly paid** | The leaseholders still owe all or part of it. |
| **Paid** | The club holds the money. |
| **To be paid back** | The tenancy has ended and the club still holds money. |
| **No payment recorded** | The tenancy has ended, but nobody recorded a payment. If it was paid, record that now. If not, set the amount to 0 on the plot. |
| **Settled** | Nothing is open. |

Click the plot number to open the deposit on the plot.

## Requesting the payment {#requesting-the-payment}

On the plot's **Deposit** card, click **Payment request**. You get a PDF letter
with the open amount, the club's bank account and the payment reference,
e.g. "Deposit plot 12". Leaseholders with different addresses each get
their own copy. Parcella doesn't send the letter: print it or attach it to an
email.

The bank account comes from the
[Club settings](../../administration/settings.md). Leaseholders appear only
after the plot has been assigned to them.

## Recording payments {#recording-payments}

On the plot's **Deposit** card, open **Record a payment**:

| Field | What it does |
|---|---|
| **Type** | **Received**, **Paid back** or **Kept back**. |
| **Amount** | The open amount is suggested. Partial payments are fine. You can't pay back or keep back more than the club holds. |
| **Date** | Today or earlier. |
| **Account** | The bank account or cash box. Only shown if you use the **Finances** module and have an active account. |
| **Note** | Optional; for **Kept back**, the reason is required. |

If you [import a bank statement or add a booking](bank-accounts.md),
Parcella suggests deposits with exactly that amount. Then don't record the
payment here as well.

!!! tip "Money you keep back"
    If you keep money back for an unpaid invoice, also record it as a payment
    on that invoice, without an account. Only then does the invoice count as
    paid, and the amount as income.

## When the leaseholders change {#when-the-leaseholders-change}

The old deposit ends and stays under **Former deposits** on the plot until it is
paid back. The new leaseholders get their own. If one person stays on the
lease, their old deposit isn't carried over: record it as paid back and as
received on the new one.
