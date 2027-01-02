# 004 · Posting and valuation

Store money as integer KES cents. Use exact decimal quantities to three places on the
server and integer thousandths on the client. Carry weighted cost as a ratio of value
to units. Round once per final line, half up to the cent. Never round the moving average
before multiplying. Reversals negate stored amounts and original cost allocations.
For partial returns cap cumulative amounts at the original, allocating the residual
on the last return. Reject returns beyond the quantity sold.

## Posting examples

| Event | Debit | Credit |
|---|---|---|
| Purchase | Inventory | Cash, bank, M-Pesa or supplier payable |
| Completed sale after discount | Actual payment accounts and customer receivable | Sales |
| Known sale cost | COGS | Inventory |
| Return | Sales returns and inventory if resalable with known cost | Refund account or receivable, and original COGS for the restored value |
| Debt repayment | Payment account | Receivable |
| Expense or stock loss | Operating expense or stock loss | Payment account or inventory respectively |
| Owner deposit or draw | Payment account or drawings respectively | Capital or payment account respectively |
| Agent customer deposit | Cash | Agent float |
| Agent customer withdrawal | Agent float | Cash |
| Earned commission | Receiving account or commission receivable | Commission income |

Require at least two nonzero lines and equal debits and credits per posted journal.
For unknown cost, post the balanced proceeds only, retain an explicit unresolved cost
record and flag stock valuation and profit as incomplete. Never generate a zero cost
substitute. A later correction appends a linked journal. Nonfinancial events such as
a draft never create a journal. Transfers affect account flows once on each side.

## Hand checks for T6–T14

Two units at 10000 cents plus three at 15000 yield 65000 / 5 = 13000 cents per unit.
Sell two for 40000 total on credit. On sale date revenue is 40000, COGS 26000,
gross profit 14000, cash flow zero and remaining value 39000. Collect 12000 later.
Receivables fall to 28000 with no new revenue. With expenses 3000, loss 1000 and
commission 500 the period net is 10500. A separate half-cent test sells 0.500 unit
at 101 cents per unit for 51 cents. Closing cost of a fully depleted lot must reconcile.

Recognize completed sales less returns on their business dates, including credit.
Gross is revenue less COGS. Net deducts expenses and stock losses and adds other income.
Compute actual inflows less outflows per cash, bank and M-Pesa account separately.
Report unitemised revenue amount and share of completed sales before returns, with returns
shown separately. If denominator is zero show unavailable. A 10000 unitemised sale
alongside 40000 itemised is 20% unknown, so total profit cannot be exact.

Allow negative stock and flag it. Snapshot the last valid average at server application
if available. If replenishing nonpositive stock, flag prior shortfalls for reconciliation
and use known new receipt cost for remaining positive units. Never divide by zero.
Count mode estimates opening plus received less closing. Display “estimated” in both
languages on every surface. Keep this separate from posted sales, flag losses, returns
or overlapping itemised records for review and never infer a payment account from a count.

## T4 · Presentation

Both supported languages show KES, comma grouping and two fractional
digits. Format integer cents directly, including negative amounts. Do
not round during display. The formatter does not calculate balances.

[Dart web integers](https://dart.dev/resources/language/number-representation)
can lose precision outside the safe range. Refuse to format values beyond
±9,007,199,254,740,991 cents on web. This is a display constraint, not a
ledger limit. Before wiring money responses, verify the wire format
preserves every cent before decoding. Do not silently clamp a value.

For current shop activity and recent sign-ins, display UTC timestamps
at Nairobi UTC+03:00 with the device language override. Recheck the
time zone data if rules change. Historical imports and report boundaries
require server-side Africa/Nairobi conversion, including historical offsets.

## T6 · Receiving stock

Each received line carries its total cost in integer cents, after any
line rounding. Validate quantities at most three places and use the
catalog quantity bound. Use signed bigint limits for stored cents.
For a positive balance, add the line cost to its carrying value and
add the quantities. A missing opening value keeps the result unknown.
A known free lot is distinct from an unpriced one.

When a receipt covers negative stock, flag the covered quantity even
if the line is free. Allocate the receipt cost to the units left over,
rounded half up once. Keep the residual cents for reconciliation of
the earlier shortfall. For example, receiving one unit costing 101
cents against a shortage of 0.500 leaves 0.500 worth 51 cents and
50 cents to reconcile. Never change the original sale. Nonpositive
balances have no current average. Preserve any last valid cost
snapshot separately when posting movements.

Receipt calculations are pure. The posting service must authorize and
lock the shop's products, retain the full line cost, before and after
balances and reconciliation details, and link a reversal to the
specific unreversed movement. Equality of balances alone cannot prove
the movement is current. Restore the original values on reversal.

## T6 · Stock adjustments

An owner supplies the current product unit, expected stock sequence
(zero before any movement), a fresh UUIDv4 and a reason. A stale sequence
conflicts even if quantity happens to match. Preserve the original
movement and append the adjustment and its audit in one transaction.

Damage, theft and expiry specify a positive quantity removed. Allocate
loss once from the original ratio, half up, leaving the remaining cents
on hand. Removing 0.500 from 1.000 worth 101 cents leaves 50 cents.
A shortfall below zero leaves the balance unvalued and needs
reconciliation. Never invent a price for missing stock.

A count specifies the physical closing quantity, including zero.
Keep an unchanged count as an observation. For a lower count, use
the same allocation to value remaining units. An increase with no
price evidence makes total value unknown. Zero units always carry
zero cents. Count differences are observations for later estimation,
never automatically booked revenue, cash, or a classified loss.

## T7 · Ledger accounts

Use one account per shop and purpose for the initial chart. Resolve it
on first use in the selected owner's transaction. The database generates
no starting amount. A balance comes from entries only. Each account gets
a server-generated UUID. The shop and kind identify the same account
across retries, even when callers race to create it.

The application role can read and insert accounts only with active owner
scope. PostgreSQL [row security](https://www.postgresql.org/docs/19/ddl-rowsecurity.html)
also checks the creator at insertion. A trigger records the creation in
the same transaction. Changes and deletion are denied. Attendant sales
will need a separate restricted posting path that never exposes account
balances or cost entries. Never grant an attendant owner access to post.

## T7 · Opening entries and corrections

The initial ledger workflow opens each cash, M-Pesa,
bank or agent float account separately. A missing opening has no posted
amount. A positive balance debits the selected account and credits
capital. For a negative opening, swap the sides. Reject a zero journal.
Opening entries and their corrections represent starting positions.
Exclude them from income, expenses and period cash movements.

The operation UUID identifies the journal. Its source ID identifies
the selected account. One initial opening is allowed per shop and
account. Append a reversal referencing the current opening, then a
replacement referencing that reversal. Each journal has at most one
successor. Preserve a previous success on exact retry, including after
a correction. Require a new request ID for a new action.

An insert trigger requires the predecessor to exist in the selected
shop, refer to the same account and have the opposite event type. At
commit a deferred constraint trigger checks both lines, their accounts,
equal totals and the exact original allocations for a reversal.
The same transaction records the audit event. A unique position per
journal and a bounded insert policy prevent adding lines after commit.
The two-line shape applies only to this initial opening workflow.

## T8 · Pricing one sale line

Use the catalog price and current stock snapshot selected by the server.
Round quantity times unit price half up once per line. Treat a discount as
a fixed whole-line amount in cents, limited to the rounded selling amount.
A discount affects revenue only. A line may contribute zero to a basket.
Do not create an empty journal. Only an owner may apply a discount.

Allocate COGS from the current positive balance at its full value ratio.
If a sale crosses zero, cost the full quantity at that ratio and flag the
negative balance. For subsequent sales from nonpositive stock, use a
separately retained, known positive-quantity snapshot if available.
An unpriced positive balance cannot inherit an older cost. Leave COGS
unknown when there is no valid basis. Depleting a lot clears its stock
value even when the sold goods had unknown cost.

An amount-only sale records positive revenue with unknown cost and no
inventory movement. Payment and credit allocation are separate from pricing.

## T8 · Split payments

Use one amount-only entry or a basket of priced products. The basket
must have positive net revenue. Require explicit integer cash, M-Pesa
and credit shares that sum exactly to that amount. An unpaid difference
never creates debt automatically. Only cash and M-Pesa are receipts at
sale time. A credit share requires an owner and a customer reference.
Resolve that reference under the current shop before accepting a sale.
Customer management and repayments remain in T13.

Keep the known cost subtotal for posting and mark total COGS incomplete
when any line lacks a basis, even if discounted to zero. Track revenue
without cost separately from amount-only revenue because a priced
product can also lack a cost.

## T8 · Partial item returns

For a sale line with original quantity Q and discounted revenue R, the
refund for increasing the returned quantity from A to B is the difference
between round(R × B / Q) and round(R × A / Q). Use half-up integer cents.
Apply the same rule independently to the stored original COGS if known.
This keeps the cumulative refund independent of how many requests split it.
At B = Q the entire original amount has been allocated.

Read A from prior accepted returns under a lock. Require 0 ≤ A < B ≤ Q.
Never derive amounts from a new selling price or today's stock. Only
restore the allocated cost to inventory for goods that can be resold.
Unknown cost remains unknown. A return may affect quantity without
moving money when its allocated refund is zero.

## T8 · Recording an unitemised sale

Accept positive integer cents matched by nonnegative cash and M-Pesa
shares. This records tender only. It does not verify any M-Pesa message.
Debit each tender received and credit sales once. Keep the full amount
as unitemised revenue with unknown COGS. Do not move stock.

The server locks the acting account alongside staff changes and rechecks
access before writing. The receipt UUID also identifies the journal.
An exact retry by the same member in the same shop returns the original
ID. Changed fields and collisions with another journal are conflicts.
The shop owner can see all receipts. Attendants can see only their own
receipts and cannot select accounts or read the ledger.

A private database trigger derives accounts from the selected shop and
tender, verifies both journal totals and records the audit event in the
same transaction. The application cannot insert a sale journal directly.
Opening balances and their reversals remain separate chains, including
when an account ID happens to match a receipt ID.

## T8 · Item basket before posting

Use one line per product and sort by product UUID. Repeated taps must
increase quantity on the same line so two entries cannot independently
consume the same balance or divide a rounding decision. Use the same
100-line limit as purchases for a bounded request. Accept only the
product ID, unit, positive thousandths and a nonnegative line discount
in cents. Only the owner may supply a nonzero discount.

Resolve active products in the selected shop and lock stock before
pricing. A changed unit conflicts. Recalculate from server prices and
reject a tender mismatch. The priced basket contains private cost
information and must stay inside the posting service. Identical retries
must use the stored result before looking up current prices or stock.

## T8 · Private item valuation snapshots

For the owner posting path, load the current catalog and movement heads
under the existing shop stock lock. Catalog changes take the same lock
after locking the actor. A committed price edit either precedes the
snapshot or waits for the transaction to finish. A snapshot must stay
inside that transaction.

For a depleted product, look back to the most recent positive quantity
with a known value, excluding undone receipts. An explicitly free lot
has a known value of zero. A positive balance with missing value stays
unpriced. Reject a partial lookup if any product is missing or archived.
The owner helper denies attendants. Their posting path must calculate
cost privately without granting them any stock value reads.

## T8 · Atomic item sales

Record the canonical basket and tender under the active actor. Check
replays before reading today's prices. Cash and M-Pesa debits cover the
discounted sales credit. Add the known COGS debit and equal inventory
credit only for the known subtotal. A missing line cost remains null,
including when the sale contains other lines with a known cost. Reports
must check the lines before presenting a margin.

Under the shop stock lock the owner service checks the Python valuation.
For both roles a private PostgreSQL trigger independently reads current
products in UUID order, computes cost using exact numeric arithmetic,
posts immutable lines and one stock movement per line, checks both sides
of the journal and appends the audit event. Any failure rolls back the
receipt and its effects together. Attendants can replay their own
request without selecting any priced lines or ledger entries.

## T8 · Historical receipt details

The item sale keeps an immutable customer-facing copy of both product
names, unit, selling price, quantity, line discount and revenue. The
database derives it under the product locks and replaces any supplied
copy. A rejected sale rolls back the snapshot too. Sale lines remain
the private source of inventory costs. Owners can read the shop's
receipts and attendants can read their own while still members.

For a sale predating this snapshot, keep the original tender and mark
item details unavailable (null). Reading today's catalog could attach
a renamed product or a changed selling price to an old sale. An amount
sale instead has an empty list because no items were recorded.

## T8 · Refunds for items that cannot be resold

The first return service handles a single original sale line and only
goods confirmed unsuitable for resale. An owner records the actual cash
and M-Pesa refunded. Require the exact cumulative revenue allocation.
Cap each tender across all lines at what that receipt collected by that
method. No payment is initiated or verified. Reject other settlement
arrangements until their accounting rules are defined.

Preserve the original allocated cost, including unknown cost, for audit.
Leave stock and COGS unchanged because no goods re-enter inventory.
Debit sales returns and credit the refunded tender accounts atomically.
A zero-cent share records the quantity and audit event without creating
a zero-value journal. The service uses a shop lock for replay checks.
The database serializes return allocations per receipt and rechecks
the quantity, original cost and cumulative payments under row security.
This step has no HTTP route. Resalable goods need their own stock
movement and cost reversal before they can be accepted.

## T8 · Valuing a resalable return

Compute the cost reversal from the same cumulative interval as the
refund. Include previous non-resalable returns in that interval. When
the shop has negative stock, use the first returned units to cover the
shortfall. Split the interval at exactly that quantity using the original
line ratio. Only the remaining cost belongs to positive units on hand.
Track the covered amount separately for reconciliation.

For example, sell three units costing two cents in total. Starting
at minus one unit, return two. The cumulative cost at one unit and
at two units is one cent in both cases. The first cent covers the
shortfall and the remaining unit carries zero cents. Splitting the
rounded one-cent refund cost in half would misstate stock value.

A known zero cost is distinct from missing cost. Preserve unknown cost
for any covered shortfall with no basis. A positive balance containing
unpriced units has unknown total value. Zero units carry zero cents.
This calculation alone does not change stock or create a journal.

## T8 · Posting a resalable return

Require the owner to choose the disposition explicitly. An identical
retry preserves it. Refuse to change it by reusing a key. Existing
returns remain non-resalable. Require an active product in the original
unit for stock restoration. A new entry references one original sale
line. Record the prior returned quantity under the receipt lock.

Post one stock movement and a single balanced journal in the refund
transaction. For the known original cost allocation debit inventory and
credit COGS. The full reversal includes the portion covering negative
stock. Keep that portion separate from the value of units on hand.
When cost is unknown, retain null for the cost and for the value of any
shortfall covered. Never create a cost entry without a known basis.
A zero-cent refund may still reverse cost. Record an audit event even
when both pairs of journal entries are absent.

The database derives the movement and amounts. The service compares
the result to its own calculation under the stock lock before commit.
An inconsistency, key conflict or posting error rolls back every part.

## T8 · Customer references for credit sales

An owner may create a private customer reference for a single shop. Use
a UUID and a short label that lets the owner recognise the customer.
Labels may repeat. Never match a debt by label or collect a phone number
for this step. Treat the label as private even when it is an alias.

Resolve the UUID under the selling owner's current shop transaction
before posting any credit share. A missing or inaccessible reference
cannot support credit. A retry must match shop, actor, ID and label.
Creation records an audit event with identifiers only and creates no
debt, revenue or cash flow. Only expose IDs and labels in bounded pages to
the owner choosing a credit recipient. Keep labels out of query strings.
Contact details, customer management, repayments and anonymisation
remain in T13.

## T8 · Recording an amount sale on credit

A positive credit share requires the selected shop's owner and an
existing customer in that shop. The amount, customer ID and all three
shares belong to the retry comparison. The original sale remains
unitemised with unknown cost. On the sale date debit only actual cash
and M-Pesa received, debit receivables for the unpaid share and credit
sales once for the full amount. Omit zero lines.

The same transaction creates an immutable debt row for the credit
share, keyed by journal ID and dated at the sale time. This row is the
customer detail for the journal debit. Never count it as a second
receivable. Preserve the original sale total and credit amount on its
receipt without exposing the customer label or ID. Both sale routes
require the customer and a positive credit share together. Send all
shares explicitly. A short payment by itself never creates debt.

The database uses a restrictive insert policy in addition to the
existing membership policy. Mutually exclusive trigger conditions
separate paid and credit sales. See PostgreSQL 19
[policy composition](https://www.postgresql.org/docs/19/sql-createpolicy.html)
and [trigger conditions](https://www.postgresql.org/docs/19/sql-createtrigger.html).
The reverse migration refuses to remove stored credit history.

## T8 · Entering credit at checkout

Only an owner who chooses Credit and selects a customer can submit
a credit share on an amount or item sale. For a basket, calculate
the unpaid amount from the sum of rounded, discounted lines. Clear
the credit selection when editing the basket or switching away
from credit. Show the customer ID alongside
the label to distinguish duplicate names. A new reference is saved
separately and remains available even if the owner cancels the sale.
Keep the selection local to this shop and screen. Discard it on lock
or loss of access. Do not include labels in the sale or receipt.

In credit mode only, a blank cash or M-Pesa field means zero received
in that account. Show the positive unpaid remainder before saving.
Use integer cents for both preview and submission. Send all three
shares and the customer ID explicitly. Preserve each request ID and
body across retries after an uncertain response. Never retry a sale
as a new sale automatically.

## T8 · Posting itemised credit

The item sale service resolves a customer under the active owner's
shop transaction before posting any credit. Replay requires the same
actor, basket, three tender amounts and customer. Keep the original
label and ID out of receipts. The item endpoint accepts full or partial
credit and returns the original sale ID. Payment-only returns are blocked
on these sales by the service and the database, even when the proposed
refund fits the paid share. A future return must reconcile the debt
and any refund in the same transaction.

The database checks all three shares against the discounted total.
Debit the actual amounts received and the unpaid receivable separately.
Credit revenue once. With known cost, add the COGS debit and inventory
credit. This needs up to six journal lines for sales. Return journals
retain their existing limit. Create one debt entry for the unpaid share
with the journal ID and sale date. Preserve unknown costs on the lines.

The customer policy applies to item reads and inserts in addition to
existing shop and actor policies. Rolling back the migration requires
that no itemised credit history would be discarded.

## T8 · Planning a return against credit

Working assumption for the pilot. Apply a return to the outstanding
debt on that sale first. This avoids a cash payout for goods the
customer has yet to pay for. A 1,250-cent return with 550 cents still
due reduces the debt by 550 cents and requires exactly 700 cents back
in actual payments. The owner specifies the cash and M-Pesa amounts.
Never infer a transfer, initiate a payment or treat debt relief as
money leaving the shop.

Use the original discounted line's cumulative return allocation once.
Read the outstanding amount and remaining cash and M-Pesa limits from
the same locked sale across all its lines. Never use the customer's
other debts. Reject a refund above either remaining tender or an
allocation that does not add up. A zero-cent return can still affect
stock. Preserve unknown cost independently of the tender calculation.

This calculation alone posts nothing. Keep payment-only returns closed
to credit sales. Before enabling them, require an append-only reduction
tied to the original debt, stock and journal updates in one transaction,
plus database enforcement and replay tests. T13 must account for any
repayments before computing the outstanding amount and refund limits.

## T8 · Posting an item return against credit

Use the append-only return as the debt reduction. Its debt reference
is the original sale ID. The database checks the customer, shop and
original amount against that debt. Keep the link even for a zero
reduction after earlier returns. The original debt and receipt stay
unchanged. For this sale, subtract the sum of linked reductions from
the original debt to find the unpaid amount before repayments.

The owner must confirm the exact reduction and the actual money out.
Recheck the remaining amounts across every line under the receipt lock.
A replay must match the original disposition, quantity, reduction and
payments. An old payment-only request cannot replay a credit return.

Debit sales returns and credit receivables for the debt reduction
and the respective payment accounts for amounts refunded. For resalable
goods with known cost, debit inventory and credit COGS as for paid
returns. Omit zero amounts. This can require six entries. Retain the
audit event even if no journal is needed. A failed post rolls back
the reduction, stock, ledger and audit event together.

The service and database enforce these rules independently. PostgreSQL
[trigger order](https://www.postgresql.org/docs/19/sql-createtrigger.html)
puts receipt validation before the stock allocation snapshot. The
[insert policy](https://www.postgresql.org/docs/19/sql-createpolicy.html)
keeps the paid and credit paths separate. A reverse migration must
refuse to discard a recorded credit return.
