# Product records

T5 working assumptions for Kenya and both Flutter targets.

- Require both product names (up to 120 characters each) and a unit (up to
  32 characters). The owner can enter the same name in both languages.
- A sale price is a positive integer in KES cents. Reorder levels are
  nonnegative quantities with three decimal places. Cap both cents and
  thousandths at 9,007,199,254,740,991 for exact web representation.
  Reject excess precision before saving. Database bounds alone cannot
  prevent rounding during decimal conversion.
- Keep barcodes as text so leading zeros survive. Use 1 to 128 printable
  ASCII characters without spaces, case sensitive. Use null for no code.
  Within one shop a code stays reserved after archival to avoid accidental
  reuse. Names need not be unique.
- A product belongs to one shop. The runtime login can read active products
  as an active member. Only owners can read archived products and insert
  products in the selected shop. The database grants no direct updates
  or deletion. Test changes separately before granting any edit access.
- Client-generated UUIDs identify products. Repeated creation must never
  overwrite a product or expose a conflicting record from another shop.
  Adding a product does not create a stock balance or establish its cost.

## Creating a product

Use a lowercase UUIDv4 request ID as the product ID. Require all seven
fields as strings. Alongside the ID, both names, unit and barcode, send
sell_price_cents and reorder_thousandths in canonical ASCII digits.
An empty barcode represents no code. Reject controls, padded labels,
extra fields, exponents, fractions and leading zeros in numeric fields.

Authorize every attempt against the current membership. Compare the
SHA-256 digest of the versioned, sorted creation payload, shop and actor
to recognize a retry. The digest stays separate from editable values.
An old row with no recorded digest cannot be claimed by resubmission.
Return a generic conflict for changed content, a foreign ID collision
or an occupied barcode. Never include another record in the error.

An insert trigger runs with the caller's privileges and records one
creation event with the owner's membership and the new product ID.
The transaction rolls both back together. No backfill of past events.

## Editing and archiving

Each product starts at version 1. Owners supply the current version and
a fresh request UUID when replacing product fields or archiving. The two
operations share a retry history per owner membership. Return the original
result version for an identical retry, even after a later change. Reject
different input for an existing key, a stale version or a new change to
an archived product. There is no restore or delete operation.

The runtime role can submit immutable requests only as the active owner
of the selected shop. The trigger compares the version again inside the
update and restricts the target to that shop. Archival preserves every
product field including barcode. The trigger writes one audit event with
the product ID. Roll back the request, product and event together on error.
Before T6, review unit changes against existing stock and preserve the
units and prices on historical movements and sales.
