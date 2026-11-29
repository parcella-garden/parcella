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

- **Templates are notes** in a "Signature templates" top folder of the
  notes folder, so any cloud backend works and they're edited like notes.
  Markdown with placeholders (`{{street}}`, `{{signature}}`,
  `{{board_signature}}`, a `{{#leaseholders}}` slot block for leases).
- **Parcella renders a master PDF** with the club letterhead and, from the
  same WeasyPrint render (`page.anchors`), the position of every
  placeholder. The admin uploads the master to DocuSeal once per version
  and picks it in Parcella; the layout of *that* render is stored with it.
- **A fingerprint** of the render tells the admin when the note (or the
  letterhead) no longer matches the uploaded version, with a field diff.
  Until a new upload, sendings use the old template + its layout, so a
  sending is always consistent. The confirmation checks the version, so a
  note edited after downloading can't be paired with the wrong PDF.
- **Each sending copies the master** and sets exactly the roles and fields
  it needs; the copy is archived when the request ends. The uploaded master
  has no fields at all.
- **The board** signs from a club setting (`board_signing_email`), after the
  person (DocuSeal order 1). A request completes on `submission.completed`
  (or on the person's signature if the board doesn't sign).

Rejected: DocuSeal Pro or another service (kermie: the manual upload is fine
if Parcella says when); field placement in DocuSeal (repeated work per
version); text tags (not parsed by CE on upload).

## Consequences

- One manual step per form version (download, upload, pick).
- `page.anchors` is WeasyPrint's public API (pinned to 70.0); a WeasyPrint
  update needs the render test to pass.
- **Leases:** one request per plot with a `SignatureSigner` row per person
  (n leaseholders + the board); the copy gets exactly n slots, the rest of
  the reserved space stays blank. Each person's values go to their own
  member record (applicants: at the handover). Sent before the handover
  from its preview, or for an existing tenancy from the plot page.
