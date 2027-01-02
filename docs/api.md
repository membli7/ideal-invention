# Proposed internal API

The T2 browser and Android routes below and GET /health are implemented. The table describes
the planned access model. Anonymous requests can reach health, CSRF cookie
setup, the OTP request and the two OTP verification routes only.
All other operations require credentials. Prefix shop resources with /shops/{shop_id}/.
Reject unknown fields and out-of-scope IDs. Scope lists, previews, media and jobs too.

| Resource and method | Owner | Attendant |
|---|---|---|
| GET /shops and own devices, POST /auth/android/refresh, logout or own device revocation | Own only | Own only |
| POST /shops, GET/POST memberships, GET audit | Manage owned shops | Denied |
| GET suppliers | ID and name | ID and name |
| GET products, GET stock | Includes cost | Active products, price and quantities only |
| POST products, archive, import preview/confirm, suppliers, purchases, counts, adjustments | Allowed | Denied |
| GET purchase-history | Priced orders and receipt state | Denied |
| GET deliveries | Denied | Own assignments for the current membership version, without costs |
| POST delivery-assignments, receipt-reversals | Allowed | Denied |
| POST receipts-of-stock | Receive by purchase ID | Confirm assigned quantities by assignment ID, no cost response |
| POST sales and GET own receipts | Shop-wide | Sell at server price and view own scoped receipts |
| POST returns, reversals, adjustments to prices or discounts | Allowed | Denied |
| GET/POST customers, debts and repayments | Allowed | Denied pending scoped credit workflow |
| GET/POST expenses, owner funds, cash close, transfers | Allowed | Denied |
| GET/POST opening-balances, POST opening-reversals | Allowed | Denied |
| POST mpesa preview, confirm, match and agent log | Allowed | Denied |
| POST receipt images, draft confirmation, GET draft | Allowed | Denied |
| GET reports, exports and ledger | Allowed | Denied |
| POST sync and GET scoped changes | Per operation | Same restrictions as online |

Business writes carry a UUID idempotency key. Bind it to identity, scope and validated content.
Return the canonical object ID, status, version and per-item reason codes where relevant.
Never trust client totals or caller-supplied ownership. List reads use opaque scoped cursors.
Reject invalid input with 400, missing credentials with 401, denied role with 403, invisible
object with 404, conflicting reuse with 409 and business API throttling with 429. Return localized
client messages by code. No sensitive values in errors. The T3 permission matrix must
enumerate each concrete route and method including deliberate public exceptions. Cover
success, anonymous, foreign shop, invalid role and bad input with documented exceptions.

## T2 browser login

Use HTTPS on the same origin. These routes return status codes and cookies.
Use the current csrftoken cookie in X-CSRFToken on each POST. Django also
validates the browser Origin or secure Referer. Never put credentials in URLs.
Send JSON objects of at most 1024 bytes with exactly the specified fields.
All IDs are canonical lowercase UUIDv4 strings. Reject unexpected query fields,
duplicate keys and non-string values.

| Method and path | Input | Success |
|---|---|---|
| GET /auth/csrf | No parameters | 204 sets the secure CSRF cookie without creating a login session |
| POST /auth/otp/request | phone, request_id | 202 with no body, including for retries and throttled requests |
| POST /auth/otp/verify | phone, request_id, attempt_id, code | 204 replaces any anonymous session with a Secure, HttpOnly, SameSite Lax session and rotates CSRF |
| POST /auth/logout | Empty JSON object | 204 revokes the calling device and ends its session |
| GET /auth/devices | Active session, no parameters | 200 lists active devices for the account, each with id, created_at and current |
| POST /auth/devices/{device_id}/revoke | Active session and empty JSON object | 204 revokes an owned device, including an already revoked device |

Reuse the request ID when retrying the same send. Use a new one for a resend.
Submit the code as a six-digit string. Retry an attempt with the same attempt ID.
A consumed proof never creates a second session. A lost successful reply may
require a fresh challenge. Invalid proofs return 401. Authenticated users must
log out before starting another login. The two OTP routes return 503 without an
SMS adapter. See the [authentication decisions](decisions/auth.md).

Authenticated device operations are account-scoped. Revoking a foreign or missing
device returns 404. A browser that revokes its own device clears its session cookie
in the same response. See the [browser session policy](decisions/auth.md).

## T2 Android authentication

Fetch GET /auth/csrf on the HTTPS API origin. Send its CSRF cookie and
X-CSRFToken on all writes, with the API origin in Origin. Request an OTP via
POST /auth/otp/request using the existing phone and request_id fields.

| Method and path | Input | Success |
|---|---|---|
| POST /auth/android/verify | phone, request_id, attempt_id, code | 200 returns access and refresh strings |
| POST /auth/android/refresh | Empty JSON object, with the refresh credential in Authorization: Bearer | 200 returns a replacement pair and retires the previous pair |
| POST /auth/android/logout | Empty JSON object, with the access credential in Authorization: Bearer | 204 revokes the device proven by that credential |

All successful responses use no-store. Android verification creates no session
cookie. Never include credentials in a query or URL. A wrong or revoked bearer
returns 401. Refresh allows 20 well-formed bearer submissions per direct peer
over 15 minutes, then returns 429 with Retry-After in seconds. Reusing a spent
refresh revokes the device. Serialize refresh calls and reauthenticate after a
lost refresh response. See [Django CSRF](https://docs.djangoproject.com/en/6.1/ref/csrf/)
and [the bearer header reference](https://www.rfc-editor.org/rfc/rfc6750.html#section-2.1).

## T3 route coverage

The [permission matrix](../server/tests/test_permission_matrix.py) compares
every registered path and handler, including nested and duplicate routes.
Each entry declares the allowed method and anonymous response. The suite
sends an empty JSON object for POST with a valid CSRF cookie and header.
It checks unsupported methods separately and repeats writes without CSRF.

Health and CSRF setup are public. The three public OTP operations reject
an empty object before delivery or authentication. They have no shop role.
Session, device and bearer operations belong to the account across all its
shops. A shop role never grants access to a different account's devices.
The PostgreSQL-backed browser and Android tests exercise successful requests,
invalid input, foreign ownership and invalidated credentials. For shop
routes add owner, attendant, unrelated shop and invalid input cases using
the database alongside the route entry.

## T3 shop discovery

GET /shops accepts a browser session or an Android access bearer. Requests
with both a session cookie and an Authorization header return 401. Refresh
tokens, revoked or expired devices and missing credentials also return 401.
Both roles can list their own active memberships. Return 200 with shops
(an array of id and name) and next (a cursor or null). No memberships
returns an empty array. Results use UUID order with up to 50 shops per page.

Send the next value unchanged as the sole cursor parameter. The server
checks a Django signature bound to the account and rechecks membership
on every page. A cursor conveys no authority. Invalid, repeated or foreign
cursors, extra parameters and request bodies return 400. Responses are
marked no-store. No cost, staff, phone or balance fields are returned.

## T3 shop creation

POST /shops accepts the same exclusive browser session or Android access
bearer as GET /shops and requires the CSRF cookie, current header and
trusted origin on both platforms. Send just name and request_id in a JSON
object of at most 1024 bytes, with no query parameters. The name must have
1–120 printable characters with no surrounding whitespace. Use a canonical
lowercase UUIDv4 request ID and retain it for retries.

A first-time account with no active memberships or an active owner can
create a shop. Accounts with only active attendant roles get 403. The
server assigns the owner and creates the initial audit event atomically.
Success and identical retries return 201 with id (the shop UUID) and
version (1). A changed name under the same account and request ID returns
409. Two different accounts never share a result. Use a new ID for a
different shop, even if its name matches. Missing or ambiguous credentials
return 401, invalid input 400, oversized bodies 413 and wrong media 415.
The same role rules apply to retries. The [creation policy](decisions/auth.md)
describes the database boundary.

## T3 shop audit history

GET /shops/{shop_id}/audit requires an active owner in that shop. Use
the same credentials and cursor parameter rules as GET /shops. Missing
credentials return 401. An unrelated or inactive membership returns 404.
An active attendant receives 403 and the denial is recorded.

The events array contains id, membership_id, action, reason and
occurred_at in UTC. Successful staff changes also include subject_id, the affected membership UUID. Return the newest 50 first, ordered by timestamp and
then event UUID. The next cursor is null at the end. A cursor from another
shop or account is invalid. Recheck access before decoding each cursor.
Never include contact details, submitted payloads or credentials.

## T3 membership list

GET /shops/{shop_id}/memberships lists active and inactive memberships
for that shop's active owner. Each entry in memberships contains id,
user_id, role and active. No contact details or login credentials are
included. Results use UUID order with 50 entries per page. Pass next
back as cursor until null. A cursor is valid only for the same owner and
shop. The credential and denial responses match audit history.

## T3 attendant access

POST /shops/{shop_id}/memberships uses the same login, CSRF, origin
and JSON size requirements as POST /shops. Supply only request_id,
user_id and operation. Both IDs are canonical lowercase UUIDv4 strings.
The user_id identifies a known account. Use grant to add or reactivate
an attendant and revoke to deactivate one. No role selection or owner
change is supported.

Return 200 with the membership id, including for an identical retry.
Replaying a successful operation returns its original ID even if the
state has since changed. Read the current state from the membership
list. Reusing a key with different data or sending a new request for
the current state returns 409. Invalid fields return 400. Missing
credentials return 401. Attendant and self-changes return 403. An
invisible shop or unavailable target returns 404.

## T5 product creation

POST /shops/{shop_id}/products requires a current owner. Use the same
browser session or Android access token, CSRF and origin checks as POST
/shops. Send UTF-8 application/json up to 4096 bytes for a product, with
no query parameters. This limit accommodates escaped bilingual labels.
The smaller limits on authentication and shop writes are unchanged.

Supply exactly these string fields once each.

| Field | Meaning |
|---|---|
| request_id | Canonical lowercase UUIDv4, also the new product ID |
| name_en, name_sw | Printable names, 1–120 characters each |
| unit | Printable unit, 1–32 characters |
| barcode | Empty if absent, otherwise 1–128 printable ASCII characters without spaces |
| sell_price_cents | Positive KES cents in ASCII digits |
| reorder_thousandths | Nonnegative thousandths of the unit in ASCII digits |

Labels cannot start or end with whitespace. Numeric fields have no
leading zeros except zero itself and a maximum of 9007199254740991.
See the [catalog decision](decisions/catalog.md) for retry semantics.

Return 201 with id and version 1 for creation and identical authorized
replays. A creation event in the owner's audit history identifies the
product as subject_id. Return 409 for conflicting IDs or barcodes, 400
for malformed fields, 413 for oversized input and 415 for wrong media.
With a valid CSRF check, absent or ambiguous credentials return 401.
An active attendant receives 403 and an unrelated shop returns 404.

## T5 product search

GET /shops/{shop_id}/products uses the same session or bearer rules as
GET /shops. Default to active products. Supply each optional parameter
at most once, with no body or other parameters.

- q matches part of either product name, ignoring case. Use 1–120
  printable characters without surrounding whitespace. Percent and
  underscore match literally.
- barcode matches one whole code including case and leading zeros.
  Omit q when supplying a barcode.
- archived accepts 0 for active products or 1 for archived products only.
  The archived view requires an owner. An attendant receives 403.
- cursor takes the previous next value. Keep the same membership,
  role, shop and filters when paging. Invalid parameters return 400.

Each page contains products in UUID order, up to 50, and next, which
is null at the end. Each item includes id, name_en, name_sw, unit,
barcode (empty if absent) and sell_price_cents. Only owners receive
reorder_thousandths and the integer version. Price and reorder level use the same exact digit strings as
creation. No creation digest, cost or quantity on hand is returned.

Successful pages include X-Can-Manage-Products with value 1 only
for a member allowed to manage products in the selected shop. The
client uses this display hint even on empty lists. A missing, malformed
or inconsistent hint keeps the catalog read-only. The JSON shape stays
unchanged. Never accept a hint from the client as authorization.
Every archived search and write checks membership and permission again.

## T5 editing and archiving

Use the same login, CSRF, origin and body rules as product creation.
Only the selected shop's active owner may submit either POST request.

- /shops/{shop_id}/products/{product_id}/edit replaces the label, unit,
  barcode, price and reorder fields. Supply every creation field with a
  fresh request_id, plus version as a string of canonical ASCII digits.
- /shops/{shop_id}/products/{product_id}/archive takes only request_id
  and version. It preserves the product and hides it from active searches.

Pass the current owner search result version, starting at 1. Return 200
with id and the new integer version, including on identical retries.
Replays return their original result even after a subsequent change.
Refresh the product list to see current state. A stale version, different
payload for an existing request, new write to an archived product or
duplicate barcode returns 409. A missing or foreign product returns 404.
Other errors match product creation. A successful edit or archive adds
one event with the product UUID in subject_id.

## T5 CSV preview

POST /shops/{shop_id}/products/import/preview accepts the owner's
session or Android bearer with the same CSRF and origin checks as
product creation. Send raw text/csv with optional charset=UTF-8, no
query or multipart wrapper. Follow the [catalog decision](decisions/catalog.md)
for the header, format, 128 KiB cap and 200-row limit. Count authenticated
attempts against one rolling 20-per-15-minute budget per account, shared
across shops and devices and separate from login attempts.

Return 200 with rows in file order. Each has a one-based line and either
fields (the six canonical product strings without request_id) or one
error code. Codes are columns, invalid_product, sell_price_kes,
reorder_level, duplicate_barcode within this file and barcode_taken for
an existing active or archived product in the selected shop. The preview
is advisory. It creates no catalog records and reserves no barcodes.

Return 400 for invalid file structure or query parameters, 413 for size
or row limits, 415 for unsupported media and 429 for throttling. Missing
or ambiguous credentials return 401 after CSRF checks. Attendants receive
403 and other shops 404 for a valid request.

## T5 CSV confirmation

After the owner reviews an error-free preview, POST to
/shops/{shop_id}/products/import/confirm with the same authentication,
CSRF, origin and shared upload limit. Send UTF-8 application/json up
to 512 KiB, no query, with exactly two members.

- csv contains the reviewed file as one string. Preserve the text and
  order, including line endings. The original 128 KiB file cap applies.
- request_ids is an ordered array of distinct lowercase UUIDv4 strings
  generated by the client, one per data row. Retain the entire request
  on uncertainty. Do not assign new IDs when retrying.

The server checks owner access and parses the file again. Preview state
is never trusted or stored. Each row has the same idempotency rules as
one product creation. Commit all new rows and audit events together.
Return 201 with ids in file order for success or an exact retry. Return
409 on product conflicts and 400 on row, ID or envelope errors. Other
failures match preview. A rejected batch adds no products or events
for product creation. Existing records remain untouched.

## T5 product photos

Use /shops/{shop_id}/products/{product_id}/photo with the catalog
credentials. The route never serves public content. Enforce the request
body ceiling at ingress before ASGI buffering. Exclude query strings,
headers and bodies from logs.

- POST requires an owner, origin and CSRF proof, no query and a raw
  image/jpeg body up to 2 MiB. Set Idempotency-Key to a lowercase UUIDv4
  and X-Product-Version to the current positive decimal version without
  padding. Use identical bytes and headers on retry. Return 201 with the
  photo receipt id and resulting integer version, including on replay.
  A replay may refer to a replaced photo. Reload before further edits.
  Return 409 on conflicts, 400 for invalid data, 415 for the wrong type,
  413 above the byte limit and 429 for the shared catalog upload budget.
- GET without query returns a relative url with one ticket parameter.
  Request it with the same account and origin within 60 seconds for a
  processed JPEG. Accept only that exact product path on the client.
  [Django signing](https://docs.djangoproject.com/en/6.1/topics/signing/)
  binds the random photo identifier to the user, shop and product.
  Recheck membership and product visibility on every request. Return
  404 for absent, foreign or replaced photos and invalid or expired links.
  No caching. Attendants can view active product photos and cannot upload.

Missing or revoked credentials return 401 after CSRF checks. A valid
upload by an attendant returns 403. Other shops receive 404.

## T6 · Suppliers

GET /shops/{shop_id}/suppliers returns suppliers (id and name only)
and next (opaque cursor or null). Active owners and attendants can
read up to 50 rows in UUID order per request. Optional q matches a
literal case-insensitive substring. Pass cursor with the same q, shop,
role and membership for the next page. Restart after creating a supplier.
Names can repeat, so select by ID.

POST the same path as owner with a JSON object containing only
request_id (canonical UUIDv4) and name. Both name and q accept 1–120
printable characters without surrounding whitespace. Use the same
credentials and CSRF protections as product creation. The body limit
is 2,048 bytes. Creation and identical retries return 201 with id
equal to request_id. Conflicting reuse returns 409. Missing credentials
return 401, an attendant write 403 and a shop outside scope 404.

## T6 · Stock on hand and low stock

GET /shops/{shop_id}/stock lists active products in UUID order. The
response contains stock (up to 50 rows) and next (signed cursor or
null). Keep the same low filter, shop, membership and role for every
page. Restart pagination after changes.

Both roles receive id, name_en, name_sw, unit, sell_price_cents,
quantity_thousandths and a negative flag. Owners also receive sequence,
reorder_thousandths and value_cents (total carrying value or null
when unknown). Numeric fields use decimal strings. No movements means
zero quantity, value and sequence. A positive quantity of unknown
value must never display as free.

For owners, low=1 includes quantities at or below the reorder level.
Omit low or use low=0 for all active products. Attendants cannot
filter by a private reorder threshold. The database exposes only a
scoped quantity projection to them. Invalid filters or cursors return
400, missing credentials 401, forbidden filters 403 and inaccessible
shops 404. Responses must not be cached.

## T6 · Purchase and stock writes

POST JSON below `/shops/{shop_id}/` with an authenticated principal and CSRF
protection. Include a fresh canonical UUIDv4 string `request_id` for each operation.
Reuse the same key and payload after a transport failure. Success and exact retries
return 201 with only `{"id":"<request_id>"}`. No price is echoed.

| Path | Role | Additional fields |
| --- | --- | --- |
| `purchases` | Owner | `supplier_id` (empty string if absent), `lines` (1–100 distinct products, each with `product_id`, `unit`, `quantity_thousandths`, `cost_cents` for the whole line) |
| `delivery-assignments` | Owner | `purchase_id`, `recipient_id` (active attendant membership) |
| `receipts-of-stock` | Owner | `purchase_id` |
| `receipts-of-stock` | Assigned attendant | `assignment_id`, `quantities` mapping every assigned product UUID to the exact quantity in thousandths |
| `receipt-reversals` | Owner | `receipt_id` |
| `adjustments` | Owner | `product_id`, `unit`, current stock `sequence`, `reason`, `quantity_thousandths` (absolute for count, loss magnitude for damage, theft or expiry) |

Use unsigned decimal digit strings for numeric fields. Send the current stock
sequence unchanged, without converting it to a floating point number. Its maximum
accepted input is 9223372036854775806 so the next movement fits a signed bigint.
This range applies only to the sequence. Query parameters, extra fields,
duplicate keys and malformed input return 400. Conflicts including stale changes
return 409. Refresh before deciding on a new operation. Requests above 65,536 bytes
for purchases, 8,192 for receipts or 2,048 for other writes return 413. Unsupported
media types return 415. Authentication, role and visibility failures use 401, 403
or 404 without disclosing another shop's records.

## T6 · Attendant delivery history

GET `/shops/{shop_id}/deliveries` returns up to ten assignments for the
authenticated attendant and their current membership version, in UUID order.
Only the optional signed `cursor` parameter is accepted. Use `next` until null.
Each entry in `deliveries` includes `id` (the assignment ID), `items` with
`product_id`, `unit` and `quantity_thousandths`, and `confirmed_by_me`.
This flag records the attendant's own historical submission. The owner may
have received or reversed a delivery separately. Always rely on the server
to recheck eligibility before accepting a receipt. No costs, purchase IDs,
supplier details or staff identities are returned.

## T6 · Owner purchase history

GET `/shops/{shop_id}/purchase-history` lists up to five purchases,
newest first by UTC creation time and then descending ID. Only the active
owner can read costs. Use the signed `next` value as the only `cursor`
parameter until it is null. The cursor is tied to the shop, owner and
membership access version. The response is private and must not be cached.

Each entry in `purchases` has an `id`, UTC `created_at`, nullable supplier
name in `supplier`, `total_cents`, and ordered `lines`. Each line includes
`product_id`, current labels `name_en` and `name_sw`, the ordered `unit`,
`quantity_thousandths` and whole-line `cost_cents`. All amounts and
quantities are digit strings. Product IDs identify the goods even after
renaming. Use `assignment_id` and `receipt_id` (each nullable) and the
boolean `reversed` to show recorded actions. Reversal preserves the original
receipt ID. Opening a purchase makes no changes. The write endpoints check
the latest state again and reject conflicting operations.

## T7 · Opening balances

Only an active owner can use these routes. All requests reject query
parameters. POST accepts a flat JSON object of strings up to 2048 bytes,
with canonical lowercase UUIDv4 identifiers. Use a new `request_id` per
operation and keep it for identical retries. Success returns 201 and
`id` equal to the request ID, including on replay.

- GET `/shops/{shop_id}/opening-balances` returns `openings` in kind order,
  at most one current record per account. Each has `kind`, the journal
  `id`, boolean `reversed` and signed `cents` as a string. A reversed
  record has null cents and identifies the reversal. An absent account has
  never been opened. This view excludes subsequent trading activity.
- POST `/shops/{shop_id}/opening-balances` requires `request_id`, `kind`
  (cash, bank, mpesa or agent_float), `cents` and `after_reversal`.
  Use nonzero ASCII digits with an optional leading minus, no padding,
  magnitude at most 9223372036854775807 cents. Send the empty string for
  the first opening and the current reversal ID for a correction.
- POST `/shops/{shop_id}/opening-reversals` accepts only `request_id` and
  `opening_id`. The server derives both reversal lines from the opening.
  On conflict refresh the current state before preparing another change.

### T8 · Customer references for credit

Only owners may use `/shops/{shop_id}/customers`. Use one authenticated
session or bearer identity, with the usual CSRF protection on writes.
Responses are private and must never be cached. An attendant receives
403 and an inaccessible shop returns 404.

- GET without a body returns `customers` with at most 50 objects containing
  only `id` and `label` in UUID order. Labels can repeat. Select by ID.
  Pass the returned `next` string as the sole `cursor` parameter for the
  next page. Null ends the list. The signature binds the cursor to this
  shop, membership and access version. A malformed cursor returns 400.
  Restart from the first page to refresh after creating a customer.
- POST accepts up to 2048 bytes of JSON with exactly `request_id`
  (canonical lowercase UUIDv4) and `label` (1–120 printable characters
  without surrounding whitespace). No query parameters. A successful
  request or identical replay returns 201 with `id` equal to the
  request ID. Conflicting reuse returns 409. This creates no debt.

### T8 · Unitemised sale

POST `/shops/{shop_id}/sales/amount` accepts an active owner or attendant
with the same exclusive session or bearer and CSRF rules as other shop
writes. Send a JSON object up to 2,048 bytes. All sales require the
first four strings. Only owners selling on credit add the last two.

| Field | Required value |
| --- | --- |
| request_id | Canonical lowercase UUIDv4 retained across retries |
| amount_cents | Positive KES cents, at most 9223372036854775807 |
| cash_cents | Nonnegative cash received |
| mpesa_cents | Nonnegative M-Pesa tender recorded by the seller |
| customer_id | For credit only, canonical lowercase UUIDv4 of a customer in this shop |
| credit_cents | For credit only, positive unpaid share at the time of sale |

Use ASCII digits without leading zeros except for zero itself. Cash
plus M-Pesa plus any credit must equal the amount. Always send both
credit fields together or omit both for a fully paid sale. For full
credit send zero for both cash and M-Pesa. Recording tender does not
verify an M-Pesa transaction. No discount, cost or account fields are
accepted. Attendant credit requests return 403. A missing or foreign
customer returns 404 for an owner. Retain the same customer and tender
on retry.

Success and exact replay return 201 with only the receipt ID in `id`.
A changed request or conflicting key returns 409. Missing authentication
returns 401, CSRF failure 403 and missing shop membership 404. Invalid
input returns 400, oversized input 413 and unsupported media 415.

### T8 · Itemised sales

POST `/shops/{shop_id}/sales/items` uses the authentication, tender,
request ID and response rules above. Send up to 65,536 bytes of JSON.
Only owners can include `customer_id` and positive `credit_cents`.
Supply both together, retaining the same pair on retry. Cash, M-Pesa
and credit must sum to the server total after line discounts. A short
payment alone always fails. Sales with credit use the `item_credit`
receipt format and cannot use the payment-only return operation.
Replace `amount_cents` with `lines`, an array of 1–100 distinct products.
Each line has exactly four strings.

| Field | Required value |
| --- | --- |
| product_id | Canonical lowercase UUIDv4 of an active shop product |
| unit | Exact current catalog unit |
| quantity_thousandths | Positive quantity in thousandths of the unit |
| discount_cents | Fixed whole-line deduction in cents, zero for attendants |

The server rounds each line half-up to cents using the current selling
price, then deducts its discount. Tenders must match the positive total.
A stale unit returns 409. An attendant discount returns 403. A hidden
product returns 404. The server rejects client prices, costs, duplicate
JSON fields and repeated products. Retry an uncertain result with the
same request ID, basket and tender. The response omits purchase costs.

### T8 · Read one receipt

GET `/shops/{shop_id}/sales/receipts/{sale_id}` takes the UUIDv4 returned
by either sale endpoint. Use one authenticated session or bearer token.
Owners can read all sales in their selected shop. Attendants can read only
their own. Missing or inaccessible receipts return 404. No query fields
or request body are accepted. Responses must not be cached.

A 200 response contains `id`, UTC timestamp `sold_at`, `kind`,
`cash_cents`, `mpesa_cents`, `total_cents` and `lines`. All monetary
amounts and quantities are digit strings. For kind `amount`, lines is
an empty array. Original credit on an amount sale is optional. An
itemised sale with original credit uses kind `item_credit` and requires
a non-empty list of lines and positive `credit_cents`. Paid `items`
receipts never accept this field. The value is a digit string giving
the unpaid share on the sale date.
Without that field the original sale was fully paid. Require cash,
M-Pesa and any original credit to add up to the total. Never infer
a current debt balance from a receipt. Omit customer identifiers
and labels.

For `items` and `item_credit`, each original line includes the four input
fields plus `name_en`, `name_sw`, `unit_price_cents` and `revenue_cents`
after discount. Require the sum of line revenues to match the total.
Only historical paid `items` may have null `lines` when the original
details were unavailable. Keep the recorded tender and total visible.
The client hides payment-only return controls for credit receipts.

### T8 · Return one item

POST `/shops/{shop_id}/sales/returns` requires an active owner. Send JSON
up to 2,048 bytes, without query fields. Authenticate using the existing
browser or Android flow. Use a fresh UUIDv4 `request_id` per operation
and retry with the identical body. The response contains only `id`.
The original item receipt determines which fields the owner must confirm.
A payment-only request for an `item_credit` sale returns 409. Including
a debt reduction on a fully paid sale also returns 409.

- Use the original `sale_id` and `product_id` UUIDs from an item receipt.
- Provide positive `quantity_thousandths` and nonnegative `cash_cents`
  and `mpesa_cents` as canonical digit strings.
- For `item_credit` only, include `debt_reduction_cents` as a canonical
  digit string, even when it is `"0"`. The return reduces the remaining
  debt on the original sale first. Only the balance can be paid out,
  within the remaining amounts for each tender across the entire receipt.
  The server checks all three amounts. Never supply debt or customer IDs.
  For example, a return worth 1275 cents against 1150 cents outstanding
  can reduce debt by 1150 and refund 125 via M-Pesa if available. The
  original receipt remains unchanged.
- Set `disposition` to `resalable` to restore stock or `discarded` to
  record goods that cannot be resold. The server derives cost and checks
  the refund against cumulative quantity, discount and remaining tender.

Initial success and exact retries return 201. Invalid quantity or tender,
unexpected fields and malformed JSON return 400. Missing authentication
returns 401, failed CSRF or attendant access 403, hidden or missing
shop or line 404, changed replay 409, oversized body 413 and unsupported
media 415. Responses are not cacheable. No payment is initiated.

### T8 · Preview a credit return

GET `/shops/{shop_id}/sales/receipts/{sale_id}/return-preview/{product_id}`
takes exactly one query field, a positive canonical `quantity_thousandths`
of up to 16 digits, and no body. Use an active owner session. The preview
does not reserve a balance, issue a payment or post a return.

A 200 response identifies the sale and line with `sale_id`, `product_id`
and the requested `quantity_thousandths`. All amounts are digit strings.
The sum of `debt_reduction_cents` and `refund_cents` is the allocated
value of these units after prior returns. Only `refund_cents` represents
money out. Record the actual split within `cash_limit_cents` and
`mpesa_limit_cents`. The two limits are independent maxima, never a
suggested split. Submit the confirmed amounts with the return request.
If another return changes the allocation, a fresh post with stale amounts
fails validation. Exact retries of an accepted post still return its ID.

Missing credentials give 401, an attendant 403, and an inaccessible
shop, paid sale or missing line 404. Invalid or excess quantity and
unexpected fields give 400. The response is not cacheable and contains
no customer identity, cost or payment history.
