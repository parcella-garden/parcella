# Contact persons are external contacts linked to a member

**Context:** issue #540. Some leaseholders, mostly elderly ones, have
relatives, helpers or an emergency contact. These people have never been
members and never will be. Entered as members without a "member since"
date they still counted as members (dashboard, sign-in sheet, "all
members" invoice items, announcements). It's about three people out of
200, so members shouldn't get another flag for them.

**Decision:**

- **An external contact, linked to the member they help**
  (`member_contacts`: member, contact, short remark). ADR 0096 already
  keeps contacts out of everything that works on members.
- **The parcel page only shows them**, worked out from its current and
  upcoming tenants. When a tenant leaves, their contact persons vanish
  from the parcel by themselves; a tenant with two parcels brings them to
  both.
- **Only contacts with a built-in tag can be linked.** The picker
  shouldn't offer suppliers. The tag is a normal `ExternalContactTag` with
  `system_key = "contact_person"`, created by migration 0148, so filter,
  CSV, bulk e-mail and translations work as for any tag. It can be
  renamed. It can't be deleted, nor removed from a contact that is still
  linked to a member. The code always looks for the key, not the name.
- **Permissions:** seeing the links needs read access to external
  contacts *and* members & parcels, changing them write access to the
  latter. Every signed-in user may read parcels, and these are private
  phone numbers of non-members.
- **Unlinking deletes the row**, and so does deleting the contact. This is
  an exception to ADR 0005: personal data of non-members, kept only while
  it's needed (as in ADR 0091).

**Rejected:**

- *Linking to the parcel.* Built first. After a change of tenants the old
  tenant's daughter would have stayed on the parcel until somebody
  removed her.
- *Treating members without a "member since" date as non-members.* A
  forgotten date would silently cost a real member invoices and
  invitations. `active_member_filter()` stays as it is.
- *A flag or type on members.* Every place that reads members would have
  to respect it (ADR 0096).
