# Special agreements belong to the parcel, and end with the tenancy

**Context:** Issue #568. A lease often has agreements that apply to this one
contract only ("the cherry tree may stay"). The first version was a text box
next to the "send lease" button, stored with the signature request. So a club
without DocuSeal had no place for them, and one with DocuSeal could only read
them in an old request.

**Decision:**

- **Parcella keeps the agreements itself**, in `parcel_agreements` (text,
  `valid_from`, `ended_on`), with no module flag and no link to signatures.
  They are core data of a tenancy, like its dates. Signing is one reader:
  `{{agreements}}` prints them. Any other tool reads them over the API.
- **On the parcel, for all its leaseholders together**, and shown on each
  leaseholder's member page. There is one joint lease (ADR 0150): one text
  per person could contradict the other's.
- **They end when the leaseholders change**, like `ParcelCloudFolder`: with
  the last tenancy, on a handover, or when somebody follows a tenancy that
  ran out by its date. A co-leaseholder who joins shares them.
- **Ended, never deleted** (ADR 0005). Every change is in the parcel's
  change history.
- For the new leaseholders they are entered in the handover preview and
  start on the handover date. That date is what tells them from the old ones.

**Rejected:** storing them with the signature request (see above); a field on
the member (see "joint lease"); a single text field on the parcel (no dates,
no history, and the next leaseholder would inherit it).

**Known limit:** an agreement whose start lies after the change of
leaseholders counts as one with the new ones. The handover preview lists
those, so a leftover is seen before the lease is sent.
