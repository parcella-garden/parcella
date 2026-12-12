# Inventory storage locations are a managed list, one per item

**Context:** issue #502. Inventory items had a free-text
`storage_location`. kermie wants to manage the storage locations like
the categories, and completely independent of them: club-owned grills
are in the category "Kitchen interior", and if there are several, they
can be kept in different places.

**Decision:**

- `inventory_locations` is a lookup table with the same shape as
  `inventory_categories` (name + description, unique name). An item has
  an optional `location_id` (`ON DELETE SET NULL`, like `category_id`).
  Category and location are independent columns; neither is derived
  from the other.
- **One location per item.** Pieces of one thing in different places
  are separate items ("Grill" ×2 in Shed A, "Grill" ×1 in the
  clubhouse). The "quantity per item, not one row per piece" decision
  (docs/module-inventory.md) stays: an item is a batch *at one place*.
- Migration 0141 turns every distinct trimmed free text into a location
  and drops the column. Near-duplicates ("Tool shed"/"tool shed") become
  two locations; the board merges them by hand (documented in the user
  docs). No fuzzy matching: guessing which texts mean the same place
  would silently merge places that aren't.
- Categories and locations share one service function, one set of web
  routes and one template (`inventory/lookup_list.html`), registered
  once per kind -- the router-factory idea from ADR 0003, on a small
  scale.
- REST API: `/api/v1/inventory/locations` mirrors `/categories`; items
  take `location_id` and can be filtered by it. `storage_location` is
  gone from the API, with no compatibility field: kermie didn't want a
  backward-compatibility layer for this. It ships in a minor release
  (the migration rules out a patch).

**Rejected:** a per-item location breakdown (a sub-table "Shed A: 2,
Clubhouse: 1" that must add up to `quantity_total`). It answers the
grill case inside one item, but needs a form editor for the rows, a
sum check, and loans would have to say from which place a piece left.
kermie chose separate items per place instead.
