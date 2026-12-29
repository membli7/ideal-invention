# Purchases and supplier access

Start with a supplier name and a shop-scoped identity. Supplier names
may repeat. Owners create suppliers. Active attendants can identify
suppliers while receiving stock. A supplier name grants no access to
costs, payments or contact details. Use the authenticated membership
as creator and expose only ID and name in a future selection list.

Use a client UUIDv4 for creation. Recheck active owner membership on
every attempt. A retry must match the original shop, membership and
name. Report a generic conflict on any other collision. Supplier
creation and its audit entry commit together. The audit event stores
the supplier ID without the name. No update or delete permission is
granted to the application role.

For valuation see [receiving stock](accounting.md). Before accepting
receipts, keep the product unit fixed once a movement exists and
retain the historical unit on each line.
