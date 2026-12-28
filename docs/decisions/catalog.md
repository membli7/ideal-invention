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

## CSV preview and spreadsheet output

T5 working limits for small shops are 128 KiB per UTF-8 CSV and 200
data rows. Allow an initial UTF-8 BOM. Require this exact comma-separated
header and standard double-quote escapes.

```csv
name_en,name_sw,unit,barcode,sell_price_kes,reorder_level
```

Use decimal points with no grouping or signs. Allow up to two fractional
digits for price and three for reorder level. Preserve barcode zeros.
Use the first physical line number of each record, including the header
as line one. Invalid rows have an error code and no usable payload.
Mark every valid row sharing a nonempty barcode in the file. Invalid
encoding, structure or limits reject the file. Preview never persists
uploads, assigns product IDs or changes the catalog. The owner must
review before confirmation. Check existing shop codes including archived
products and validate all fields and authorization again when committing.

For spreadsheet output, quote every cell, double embedded quotes and
prefix possible formula cells with the visible marker `text: `. Include
leading whitespace, hidden formatting and full-width variants in tests.
This changes the displayed text for risky cells. Only use it on export.
The comma-delimited representation assumes a CSV reader that respects
quoted fields. Check target spreadsheet software separately before pilot.
See [Python CSV](https://docs.python.org/3.12/library/csv.html) and
[OWASP CSV injection](https://owasp.org/www-community/attacks/CSV_Injection).

## Returning from file selection

Keep one pending CSV in memory per authenticated session. Never persist it,
upload it when the picker closes or bypass the Android PIN gate. Reopen
the selected shop after unlocking or a browser session refresh. Require
a fresh owner catalog response for the same shop before showing the
selection or review again. Clear it on logout, device change or loss of
owner access. If a shop disappears entirely, sign out to discard the
selection. Another shop cannot take over a pending import.

Preview sends bytes to the shop API. Confirmation is a separate action.
Keep the same request IDs for retries after an uncertain response.
On process loss or sign-out, check the latest catalog before starting
over. This online import is separate from T10 offline recording.

## Product photo processing

Start with JPEG only for product photos. Have the client apply orientation
and resize before upload. Accept up to 2 MiB, 4096 pixels on either side
and 12,582,912 pixels total. Reject malformed input. Re-encode RGB pixels
to a new JPEG at most 1024 pixels on a side and 512 KiB without carrying
EXIF, comments or the supplied name. Do not cache original bytes.

Run the decoder in a separate Linux process with only thread limits in
its environment, isolated Python imports, no core dumps, 384 MiB address
space, three CPU seconds and a five second timeout. This limits resource
use. It does not provide a separate filesystem or network sandbox.
Require authorization, rate limiting and bounded reads before processing.
Keep processed photos private with random names and short-lived signed
access, scoped to current membership. Check orientation, limits and
preview quality on actual phones before pilot.

Use [simplejpeg](https://pypi.org/project/simplejpeg/1.10.1/) (MIT)
for strict JPEG header reads and RGB conversion, and
[NumPy](https://pypi.org/project/numpy/2.5.5/) for contiguous pixel
arrays. Retain the bundled license notices on distribution. The local
type stub covers only the three functions used from the unmarked package.

## Private storage and retries

Store only the current processed JPEG in PostgreSQL behind forced row
security. Use the random photo UUID as its storage key. Retain request ID,
uploader, input digest and version for retries. Replacement clears the
previous JPEG column in the same transaction. This does not purge old
backups. Include those in the T16 retention policy.

Check ownership before decoding and again before writing. A retry with
identical bytes, product and version returns the original receipt even
when the decoder is unavailable. Lock the actor's user row and recheck
that receipt to serialize concurrent retries. The insert trigger compares
the product version, increments it, retires older bytes and records one
EDITED audit event. Reuse the product update and audit trigger policies
from migration 0003. No direct update or delete grants for the app role.
An attendant loses visibility when the product is archived.

## Local JPEG selection

Use the Android document picker with local files only and a browser
file input. Accept up to 8 MiB locally, at most 8192 pixels per side
and 16,777,216 pixels total. The separate server limits still apply.
Convert on the device to an upright JPEG at most 1024 pixels on its
longer side. Send only the re-encoded bytes after explicit confirmation.
Never send file paths, persist file grants or fall back to the original.

Android uses [sampled bitmap decoding](https://developer.android.com/reference/android/graphics/BitmapFactory.Options)
and [EXIF orientation](https://developer.android.com/reference/android/media/ExifInterface)
on the single reader thread. Web checks JPEG frame dimensions before
[bitmap decoding](https://developer.mozilla.org/en-US/docs/Web/API/Window/createImageBitmap)
and exports pixels from a [canvas](https://developer.mozilla.org/en-US/docs/Web/API/HTMLCanvasElement/toBlob).
Browser support for actual selection and orientation still needs a pilot
device matrix. The emulator regression uses a generated JPEG.

## Photo access in the catalog

Load a photo only when the shopkeeper opens that product’s photo screen.
Attendants can view active product photos. Owners can choose and preview
a replacement. A picker return never initiates a write. Retain one pending
photo in memory across the Android PIN gate or a browser session refresh.
Reopen the same shop after unlocking. Require fresh owner access before
redisplaying a pending selection. The server checks the original product
version on save. A stale version requires catalog reload. Clear selections
on account or device change, logout or loss of shop permission. After
process loss check the latest photo before trying another upload.

## Retail barcode formats

Start with EAN-8 and EAN-13 using the digit widths, guards and parity in
[GS1 General Specifications](https://ref.gs1.org/standards/genspecs/)
release 26.0, pages 324–326. Validate the GS1 check digit. Preserve every
digit including leading zeros. A UPC-A symbol reads as the equivalent
13-digit number with a leading zero. Do not silently rewrite existing
catalog identifiers. Use typed entry for other codes.

Sample horizontal and vertical scan lines, accept either direction and
require two lines to agree. Discard the frame if any sampled line
reveals a competing valid code. Only high-contrast, roughly aligned symbols
are targeted. Confirm the digits before use. Real-world recognition
rates, lighting, focus and performance on low-end hardware are unverified.

Use the barcode button for a single camera session in search or the
owner's product form. Request video only. The web client needs a secure
context and a browser supporting camera frame streaming. Decode locally
at most five times per second. Never persist frames. Stop after 45
seconds, on the first accepted result, on leaving the panel or when
the app becomes inactive. If the system permission dialog interrupts
the session, unlock if required and tap scan again. Manual entry
remains available. Do not bypass the PIN or keep an editor open across
session loss.

The reviewed number fills the exact barcode filter or the editable
barcode field. Search and Save remain separate explicit actions.
Cancelling within the session preserves the original input. Do not
offer a scan during an unresolved write or archive confirmation.
