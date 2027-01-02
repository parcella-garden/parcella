# Signature forms written as Markdown; fields placed by Parcella on a per-sending copy

**Context:** part 1 (ADR 0149) sends templates built by hand in DocuSeal.
kermie wants the forms rethought and written in Parcella: membership is
personal (one form per person), a lease is joint (one contract, all n
leaseholders plus the board, n = 1..many). DocuSeal CE can't create a
template from a PDF via its API, but (checked on kermie's instance,
2026-11-29) it can clone a template and set its roles (with signing order)
and fields (type, position as page fractions, default, read-only) via
`POST /api/templates/{id}/clone` and `PUT /api/templates/{id}`.

## Decision

- **Templates are `.md` files** in a templates folder the admin chooses
  freely in the configured cloud storage (any backend, ADR 0106; default
  "Signature templates"). Without cloud storage, Parcella keeps them in
  its own private uploads folder (`app/static/uploads/private/signature_templates`,
  never served from /static), filled by an upload on the form's page; the
  same upload writes into the cloud folder when there is one.
  Markdown with placeholders (`{{street}}`, `{{signature}}`,
  `{{board_signature}}`, a `{{#leaseholders}}` slot block for leases).
- **Parcella renders a master PDF** with the club letterhead and, from the
  same WeasyPrint render (`page.anchors`), the position of every
  placeholder. The admin uploads the master to DocuSeal once per version
  and picks it in Parcella; the layout of *that* render is stored with it.
- **A fingerprint** of the render tells the admin when the file (or the
  letterhead) no longer matches the uploaded version, with a field diff.
  Until a new upload, sendings use the old template + its layout, so a
  sending is always consistent. The confirmation checks the version, so a
  file edited after downloading can't be paired with the wrong PDF.
- **Each sending copies the master** and sets exactly the roles and fields
  it needs; the copy is archived when the request ends. The uploaded master
  has no fields at all.
- **The board** signs from a club setting (`board_signing_email`), after the
  person (DocuSeal order 1). A request completes on `submission.completed`
  or on the last board member's `form.completed` (issue #552: the first
  event is off unless the admin ticks it), or on the person's signature if
  the board doesn't sign.
- **Several board members** (issue #550, 2026-12-30): numbered placeholders
  (`{{board_signature_2}}`), one signing role each, asked in parallel. The
  setting lists everyone who may sign; the sender picks per document if there
  are more than places ("any two of four"). Rejected: always the first n
  addresses, because it needs an admin whenever someone is away.

- **One lease, not one contract per leaseholder** (issue #558, 2027-01-02):
  everyone already gets their own email and signs their own block. Separate
  contracts for one plot would blur the joint liability, could end up signed
  by only some, and would have to be changed and terminated in step. What a
  contract per person was meant to ensure is done inside the one lease: own
  email address, required phone, a confirmation to tick.
- **Special agreements** (issue #568): kept on the parcel, not here; a lease
  only prints them, see [ADR 0164](./0164-special-agreements-belong-to-the-parcel.md).

Rejected: forms as notes in a top folder of the notes folder (the first
version, replaced 2026-12-01). It tied the forms to the notes module and
its folder, against the rule that storage stays backend-agnostic and that
every folder is the club's own choice. DocuSeal Pro or another service
(kermie: the manual upload is fine if Parcella says when); field placement in DocuSeal (repeated work per
version); text tags (not parsed by CE on upload).

## Consequences

- **Archive** hides a document and keeps its sendings (ADR 0005).
  **Delete** removes it together with every sending of it (kermie,
  2026-12-02: test documents must be removable): their records, signer
  rows and locally kept files go; files already filed in the cloud stay.
  A webhook for a deleted sending is ignored. The confirmation says how
  many sendings go with it.
- One manual step per form version (download, upload, pick).
- `page.anchors` is WeasyPrint's public API (pinned to 70.0); a WeasyPrint
  update needs the render test to pass.
- **Leases:** one request per plot with a `SignatureSigner` row per person
  (n leaseholders + the board); the copy gets exactly n slots, the rest of
  the reserved space stays blank. Each person's values go to their own
  member record (applicants: at the handover). Sent before the handover
  from its preview, or for an existing tenancy from the plot page.
