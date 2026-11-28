# Signatures via a signing service: templates there, data mapping here, a verified webhook

**Context:** the club runs DocuSeal (Community Edition) next to Parcella
and typed members' names, plots and addresses into it by hand, then
downloaded the signed PDF and filed it in Nextcloud by hand (issue
#282). Email consent is the first document of many (membership
application, lease). Parcella is a product: most clubs have neither
DocuSeal nor a cloud.

## Decision

- **A `signatures` module, off by default**, with DocuSeal as the first
  provider behind the existing `ProviderRegistry` (as helpdesk, cloud
  storage, website). Nothing is shown while it's off; while it's on but
  unconfigured only system admins see a hint. Everything it does can
  still be done by hand.
- **Templates are built in the signing service; Parcella maps fields.**
  Verified against the DocuSeal CE source: template and one-off document
  creation via API are Pro-only, text tags aren't parsed on upload. So a
  `SignatureDocument` references a template id and maps each template
  field to a Parcella source.
- **The map works both ways**: prefill out, signed values back. Values
  only fill empty member fields; differences are offered (Apply / Ignore),
  never written silently -- the signer may have mistyped, and member data
  is the club's record. Applicants' values wait on the request and are
  applied at "Assign a parcel", the one place an applicant becomes a
  member.
- **The webhook is verified with DocuSeal's HMAC** (timestamp window,
  constant-time compare), rate-limited, idempotent and answers 200 for
  anything it doesn't act on. Files are fetched right after the response,
  because DocuSeal's download links expire.
- **Filing follows the existing folder rules** (plot folder, else a
  configured base folder, else private local storage), and never puts an
  applicant's name into a cloud path (ADR 0091). Applicants' requests are
  deleted with the applicant (CASCADE).

Rejected: drafts written in Parcella and sent as one-off documents (needs
DocuSeal Pro); setting Email consent and overwriting master data straight
from the signed form (no review); one fixed "send email consent" button
(more documents are coming; a document list scales).

## Consequences

- Admins build each document twice: the PDF with fields in DocuSeal, the
  mapping in Parcella. Changing the template's fields means re-saving the
  mapping.
- One signer per document for now; multi-party documents (lease) are a
  follow-up.
- **Processes (part 2):** a checkbox, not a new field kind: the signed PDF
  is already filed, the process only needs "signed yes/no". Signing ticks
  it and advances the stage when nothing else is missing, with no user --
  the history note names the document. A field option instead of ADR
  0136's general "stage actions": one concrete case, no catalogue yet.
- Parcella's first inbound webhook: the pattern (module flag, verified
  signature, idempotent handler, background work) is the template for
  future ones.
