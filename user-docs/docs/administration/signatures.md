# Signatures

With **Signatures**, Parcella sends a document such as an email consent
form, a membership application or a lease to a member or applicant for an
electronic signature. The document arrives by email, already filled in
with the person's data. Once it's signed, Parcella files the signed PDF
and takes back what the person filled in.

The signing itself happens in a separate signing service. Parcella works
with **DocuSeal** (self-hosted or in the cloud; the free Community
Edition is enough).

Without a signing service nothing changes: there's no button anywhere,
and you tick boxes or set **Email consent** by hand, as before.

!!! info "Who can use this"
    Setting it up: administrators. Sending a document: everyone who may
    edit members (or applicants, for applicants).

## Setting it up

1. Switch on the **Signatures** module under
   [Turning modules on and off](modules.md).
2. In DocuSeal, create an **API token** (Settings → API).
3. In Parcella, open **Administration → Integrations → Signatures**,
   choose **DocuSeal** and fill in:

    | Field | What to enter |
    |---|---|
    | **DocuSeal address** | DocuSeal's public address, the one in its emails, e.g. `https://sign.example.org`. |
    | **API token** | The token from step 2. |
    | **Webhook secret** | See step 4. |

4. The card now shows the **Webhook address**. In DocuSeal, open
   Settings → Webhooks, add a webhook with that address and tick the
   events `form.completed` and `submission.completed` (and, if you like,
   `form.declined` and `submission.expired`). Copy its **HMAC secret** (it starts with
   `whsec_`) into **Webhook secret** and click **Save**.
5. Click **Test connection**.

DocuSeal sends its emails in the language set in its own account
settings.

## Documents

Each document is set up twice: once in DocuSeal, where you upload the
PDF and place its fields (name, address, signature, ...), and once in
Parcella, where you say which Parcella data fills which field.

Under **Integrations → Signatures → Documents**, click **Add document**:

1. **Template in the signing service**: pick the DocuSeal template and
   click **Load fields**.
2. **Name in Parcella**: how the document is called in the drop-down.
3. **Can be sent to**: **Members**, **Applicants** or
   **Members and applicants**.
4. **Fields**: for each field of the template, choose the
   **Parcella data** that fills it -- first name, last name, full name,
   email address, phone number, date of birth, street, postal code,
   city or plot number(s) -- or leave it **– not filled –**. Signature
   fields aren't listed; the person always fills those in.
5. **Signing this document sets Email consent**: tick this for a
   consent form.
6. **Save**.

**Archive** takes a document out of the drop-down; documents already
sent keep their history. **Restore** brings it back. **Delete** (the bin
button) removes a document for good, together with every sending of it:
those disappear from the members' and applicants' cards. Files already
filed in the cloud stay there. Parcella asks first and says how many
sendings go with it.

## Forms from a Markdown file {#forms-from-a-markdown-file}

Instead of building a form in DocuSeal, you can write it as a **Markdown
file** (`.md`, any text editor), with placeholders. Parcella adds the club
letterhead, and you only upload the finished PDF to DocuSeal: you never
place a field there.

1. Put the file in the **Templates folder** of your cloud storage. You
   choose that folder freely on the Signatures card -- type it, or click
   **Browse…** and pick it (default **Signature templates**). Without cloud storage, Parcella keeps the
   files itself: use **Upload a form (.md)** on the form's page. The
   same upload also works with cloud storage; a file with the same name
   is replaced.
2. Write the text and put placeholders where the form needs data:

    | Placeholder | Filled with |
    |---|---|
    | `{{first_name}}`, `{{last_name}}`, `{{full_name}}` | the person's name |
    | `{{email}}`, `{{phone}}`, `{{date_of_birth}}` | their contact data, date of birth |
    | `{{street}}`, `{{postal_code}}`, `{{city}}` | their address |
    | `{{signature}}`, `{{date}}` | their signature and the signing date |
    | `{{confirm}}` | a checkbox the person must tick to sign; write what they confirm next to it |
    | `{{board_signature}}`, `{{board_date}}` | the board's signature, after the person |
    | `{{board_name}}` | the name of the board member who signs (see [Several board members](#several-board-members)) |
    | `{{board_signature_2}}`, `{{board_date_2}}`, `{{board_name_2}}`, … | a second board member, and so on (see [Several board members](#several-board-members)) |

    A width can follow a colon: `{{street:9cm}}`. Dates are printed as
    `02.01.2027`.

    In the leaseholder block of a lease, the gaps after short values close
    when the lease is sent. Everywhere else the width stays as it is: choose
    a small one where the value is short, for example `{{plot_number:1cm}}`.

3. Under **Integrations → Signatures → Documents**, click
   **Form from a Markdown file**. The page numbers its steps: upload the
   file (step 1; skip it if the file is already in the folder), then choose
   it, give the form a name and save (step 2). A file you just uploaded is
   already chosen.
   Tick **The board signs too** if the file has `{{board_signature}}`; the
   board signs with the **Board email (for signatures)** from
   [Settings](settings.md).
4. Under **Form for DocuSeal** (steps 3 to 5 on the page):
   **Download the PDF for DocuSeal**, upload it in DocuSeal as a new
   template and leave it as it is: no fields, and
   don't send it from DocuSeal (it has no fields, so the person couldn't
   fill anything in). Then reload the page in Parcella, choose the template
   under **DocuSeal template (the PDF you uploaded)** and click
   **I've uploaded it**. That list shows the templates in DocuSeal, never
   your `.md` files; a template whose name contains the PDF's version is
   already chosen.
5. Send it from Parcella, on a member's or applicant's **Signatures** card.
   Each sending gets its own copy of the template with the fields on it.

The person's data is filled in when sending, and what they change comes
back, as for any document.

**When you change the file**, Parcella shows **upload needed** next to the
document on the Signatures card, and on the document's page what changed
(fields added, removed, moved, or only the text). Until you upload the new
PDF, the previous version is sent, so a half-finished edit never goes out.

### Several board members {#several-board-members}

If two or more board members have to sign together, give each one a place
in the form, numbered without gaps (up to 9):

```
| Date             | Name             | For the board         |
|------------------|------------------|-----------------------|
| {{board_date}}   | {{board_name}}   | {{board_signature}}   |
| {{board_date_2}} | {{board_name_2}} | {{board_signature_2}} |
```

Under **Board email (for signatures)** in [Settings](settings.md), enter the
addresses of everyone who may sign for the board, separated by commas.

- **More addresses than places:** whoever sends the document chooses who
  signs, under **Who signs for the board?**. That works the same on a
  member's or applicant's card, in a process and for a lease.
- **As many addresses as places:** nothing to choose, everyone signs.
- **Fewer addresses than places:** Parcella doesn't send the document and
  says so.

The places follow the order of the addresses in Settings: the first
one chosen gets `{{board_signature}}`, the next one `{{board_signature_2}}`.
Each gets their own email from DocuSeal, all at the same time, once the
person (or all leaseholders) signed, and each has their own date. The
document is completed when all of them have signed.

`{{board_name}}` prints the name of the member with that address. If no
member has it, or more than one, the signer must type their name before
signing.

## Leases

A lease is **one contract for all leaseholders of a plot**: 1, 2 or more
people, all liable together, then the board. Write it as a form (see above)
with kind **Lease (all leaseholders of a plot)**, and put what each
leaseholder fills in and signs into one block:

```
{{#leaseholders}}
**Leaseholder:** {{full_name}}, **born** {{date_of_birth}}

**Address:** {{street}}, {{postal_code}} {{city}}, **phone:** {{phone}}

{{confirm}} I have read the contract and know that I am liable for the whole rent
together with the other leaseholders.

{{signature}} {{date}}
{{/leaseholders}}

For the club: {{board_signature}} {{board_date}}
```

The PDF reserves **Leaseholder slots** for this block (default 6), invisible
on paper. Each sending fills exactly as many slots as there are leaseholders;
the rest stays blank.

You can use the block more than once, for example for everyone's details at
the top and for the signatures at the end:

```
{{#leaseholders}}

| Leaseholder | Date | Signature |
|---|---|---|
| {{full_name:5cm}} | {{date:2.5cm}} | {{signature:6cm}} |

{{/leaseholders}}
```

- **Tables:** put the whole table inside the block, never the block inside a
  table.
- **No indentation:** start every line at the left edge. Lines indented by
  four or more spaces are printed as code.

The form's page reports both mistakes.

Outside that block, a lease can also print data of the plot. The signers
can't change it:

| Placeholder | Prints |
|---|---|
| `{{plot_number}}` | the plot's number |
| `{{plot_area}}` | the plot's area, just the number: write `{{plot_area}} m²` |
| `{{lease_start}}` | the start of the lease: the handover date, or for an existing tenancy the leaseholders' **Since** date on the plot's page |
| `{{deposit}}` | the deposit with the currency, e.g. 250,00 € (see [Deposit](../modules/parcels.md#deposit)) |
| `{{agreements}}` | the special agreements for this one lease (see [Special agreements](#special-agreements)) |

If the form prints the area or the start and Parcella doesn't have it, the
lease isn't sent and Parcella says why. That includes leaseholders whose
**Since** dates differ: Parcella can't know which one the contract means.

**Sending:**

- **Before a handover**, from [Assign a parcel](../modules/applicants.md#assign-a-parcel):
  the card **Lease** sends it to the applicant and the co-applicants you
  picked, then to the board.
- **For an existing tenancy**, from the plot's page: the card **Lease** sends
  it to its current and upcoming leaseholders, then to the board.

Everyone gets their own email with the whole contract and signs for
themselves:

- **Own email address:** each leaseholder needs one. If one is missing or two
  people share the same address, Parcella doesn't send the lease and says so.
- **Phone number:** with `{{phone}}` in the block, nobody can sign without
  entering one.
- **Having read it:** with `{{confirm}}` in the block, nobody can sign without
  ticking the sentence next to it.

All leaseholders sign at the same time; the board only gets the email once
all of them have signed. What each leaseholder fills in goes into **their
own** member record (for applicants: at Assign a parcel), and the signed
contract is filed once, in the plot's folder for the new tenants.

### Special agreements

Something only applies to this one lease, for example a tree that may stay or
a deposit? Enter it on the plot's page in the card **Special agreements** (see
[Parcels](../modules/parcels.md#special-agreements)), for a handover in the
preview of **Assign a parcel**. Then send the lease:

- `{{agreements}}` prints what applies when the lease starts, so everyone
  reads it before signing. An agreement with an end date gets that date added.
- Without agreements, the contract says "None."
- There is room for about eight lines. If the agreements don't fit, Parcella
  doesn't send the lease and says so: shorten them, or put them in an annex.
- If the form doesn't contain `{{agreements}}` but the plot has agreements,
  the card **Lease** warns you.

In the form, put the placeholder on a line of its own.

## Sending a document

On a member's page, the **Signatures** card (also reachable with the
**Send for signature** button next to **Email consent**) and on an
application page, the **Signatures** card:

1. Choose the **Document**.
2. For a member with several addresses, choose the **Email address**.
3. Click **Send for signature**.

DocuSeal emails the document to the person. The prefilled values can
still be corrected there. The card lists every document sent, with its
status: **Sent**, **Signed**, **Declined** or **Expired**.

If a document stays on **Sent** although everyone has signed, click
**Check status**: Parcella asks DocuSeal, updates the status and files the
signed PDF. The button is on the member's, applicant's or (for a lease)
plot's page. If you need it often, check the webhook's address, secret and
events in [Setting it up](#setting-it-up).

## When it's signed

- **The signed PDF and the audit log are filed**: in the member's plot
  folder in the cloud. For a member without exactly one plot folder, or
  for an applicant, they go into a subfolder of the
  **Results folder in the cloud (signed documents)** (Integrations →
  Signatures; type it or pick it with **Browse…**). Leave that folder
  empty, or work without cloud storage, and they're kept in Parcella only. Either way you can open them
  from the card (**Signed document**, **Audit log**).
- **Email consent** is switched on, if the document is set up that way.
- **What the person filled in comes back:**
    - Empty fields of the member are filled in.
    - A value that differs from what Parcella has is shown on the card,
      e.g. a new email address, with **Apply** and **Ignore**. Nothing
      is overwritten without you.
    - For an applicant, the values are shown under
      **From signed documents** and go into the member's data when you
      [assign a parcel](../modules/applicants.md#assign-a-parcel). If
      several documents were signed, the latest one wins.

If filing fails (cloud not reachable, for example), the card says so.
The signed original stays in DocuSeal.

## In a process

A checkbox in a [process](../modules/processes.md#moving-on) can wait for
a signature: in the template editor, choose a document under
**Ticked when this document is signed**. The process page then has a
**Send for signature** button next to that checkbox. Once the document is
signed, the box is ticked, and if nothing else is missing in the stage,
the process moves on by itself.

## Related

- [Integrations](integrations.md) -- the other connections
- [Members](../modules/members.md) -- Email consent
- [Applicants](../modules/applicants.md) -- assigning a parcel
