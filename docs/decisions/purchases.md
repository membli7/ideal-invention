# Purchases and supplier access

Start with a supplier name and a shop-scoped identity. Supplier names
may repeat. Owners create suppliers. Active attendants can identify
suppliers while receiving stock. A supplier name grants no access to
costs, payments or contact details. Use the authenticated membership
as creator and expose only ID and name in the selection list.

Use a client UUIDv4 for creation. Recheck active owner membership on
every attempt. A retry must match the original shop, membership and
name. Report a generic conflict on any other collision. Supplier
creation and its audit entry commit together. The audit event stores
the supplier ID without the name. No update or delete permission is
granted to the application role.

For valuation see [receiving stock](accounting.md). Before accepting
receipts, keep the product unit fixed once a movement exists and
retain the historical unit on each line.

## Owner-priced orders

An order records the cost authorized by the owner. Placing it has no
effect on stock, money or expenses. Only a later receipt can apply
the cost to inventory. Any assigned attendant must use a separate
quantity-only path. The order and its lines are invisible to attendants.

Use a client UUIDv4 per order, an optional supplier from this shop
and 1–100 distinct active products. This initial limit bounds a single
transaction. Require the current unit, positive integer thousandths and
explicit extended cents on every line. Zero means free. Reject a missing
price. Each line accepts up to the catalog's safe integer limit. Compute
the total as a server integer even when it exceeds the web integer bound.
Use decimal strings when transporting totals.

Store lines in product UUID order so input order does not affect replay.
Retry only for the same actor, shop, supplier and exact lines. A replay
checks historical facts even when the catalog has changed. Use forced
row security and insert-only writes. Unique positions within the declared
count leave no room for later additions. A deferred database check
requires a complete set of lines and the exact total before committing
the creation audit. Recheck the active product and unit under lock when
receiving, since an unreceived order does not freeze the catalog.
