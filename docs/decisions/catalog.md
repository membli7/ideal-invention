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
