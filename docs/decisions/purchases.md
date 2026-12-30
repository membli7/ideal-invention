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

## Owner receipt

Receive a complete order in a single shop transaction. Recheck the
membership and the exact request ID, order and actor for a replay.
The owner submits a purchase ID. An assigned attendant submits
an assignment ID and the quantities counted. Both routes use the
same receipt endpoint. The server checks the caller and the order
inside the transaction. T6 records stock only. Ledger posting and
payment accounting remain separate work.

Take a [transaction advisory lock](https://www.postgresql.org/docs/19/functions-admin.html#FUNCTIONS-ADVISORY-LOCKS)
per shop before reading any current balances. Use this same lock for
every future stock writer, with PostgreSQL read committed isolation.
This trades per-shop write parallelism for a deterministic sequence
across products. The low 63 bits of the shop UUID are only a lock
key. A collision can delay another transaction. Access decisions use
the full UUID. The stock sequence and previous snapshot are checked
independently of the lock.

Use server-side line costs, never a client balance. Store each original
line link, sequence, before and after quantities and values, shortfall
and residual in an append-only movement. Check active product and unit
again at receipt. A composite foreign key protects the unit after the
first movement. Product label and price updates remain possible.
Require a complete set of movements before the receipt and audit event
can commit. A duplicate request after product archive returns the
original ID without repeating the receipt.

## Reversing a delivery

Allow an owner to reverse a complete receipt once. Check each original
movement ID against the current product head under the same stock lock.
A matching balance alone is insufficient. If even one line has a later
movement, reject the whole request. A stale delivery needs separate
reconciliation. Do not recompute past costs or edit the original rows.

For each product, append a movement with swapped opening and closing
balances and a unique link to the original. Retain shortfall and
reconciliation amounts as magnitudes. A reversal cancels the original
amounts, so downstream reporting must subtract those magnitudes.
The database checks each inverse against the original and requires
the full count before committing the audit event. Repeating the same
request cannot reverse twice or change the target. To record a corrected
delivery, create a new order with its own identity.

## Assigned deliveries

An owner assigns one unreceived order to one active attendant in
the same shop. Use staff-management scope to check the recipient
and the same transaction lock as receiving. Replays must match the
original shop, owner, order, recipient and membership access version.

Create an immutable, quantity-only copy of the expected lines in the
assignment transaction. The attendant reads only the product IDs,
units and expected thousandths through the service. Never expose the
priced order, value history or other attendants' assignments. Revoking
a membership advances its access version. Reinstatement cannot revive
old assignments. For a revoked assignment the owner may still receive
the goods. Reassignment is outside this first workflow.

## Attendant confirmation

Require a complete map of product UUIDs to canonical positive
thousandths strings and an active assignment. Keep the map as
immutable request evidence. Actual quantities remain three-place
decimals. A changed payload or second receipt conflicts. Owners use
their existing receiving path and can reverse an attendant receipt.

Only the assigned attendant can create the confirmation. An insert
trigger rechecks membership under a row lock and compares the entire
map against the order. It locks active products and posts the receipt
and movements inside the same stock transaction. Unknown values stay
unknown. For shortages use numeric integer division with half-up
rounding. Reject all lines together on mismatch or overflow.

The application role cannot select priced rows as an attendant.
The [trigger function](https://www.postgresql.org/docs/19/sql-createfunction.html)
runs under the migration role with a fixed search path and no public
execute permission. Forced policies limit that role to the selected
shop and trigger depth. Run the existing receipt constraint trigger
immediately within that context, then restore deferred checking.
Never expose database diagnostics in HTTP responses.

## Reopening a purchase

Owners open purchase history from Stock. The client reads
`purchase-history` for the selected shop and keeps only the current
page in memory. Show current product names alongside the recorded
quantities, units and costs. Use the purchase ID for the order and
the receipt ID for reversal. Never create a purchase from a history
row. Reopening, refreshing and changing pages are read-only.

An open purchase permits receipt. Assignment is available only
before the first assignment. A received order permits a reversal
request, subject to the server checking the latest movements.
A reversed order has no remaining stock actions. After a lost
response, retry the original request ID and body. If a page fails,
clear the old prices and offer retry or a fresh start on page one.
Clear the view on access loss or Android lock.
