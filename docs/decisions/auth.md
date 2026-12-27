# 002 · Identity and isolation

Normalize phone numbers before uniqueness checks. Use framework authentication and
maintained libraries. OTP requests return uniform responses. Bind an expiring hashed
challenge to its purpose, limit by phone and IP and atomically consume once. The development
SMS fake captures delivery in memory without printing codes. Test with a fake clock.

Web sessions use HttpOnly, Secure, SameSite cookies and CSRF checks. Android keeps short
access and rotating refresh credentials in platform secure storage. Check device revocation
on each request, including refresh. Revoke a replayed refresh family. PIN unlock protects
local access only. A new login cannot inherit another user's pending queue.

Resolve active membership before setting transaction-local database context. Use scoped ORM
queries and restrictive PostgreSQL policies on reads and writes. Missing context denies
access. Force row security and use a non-owner runtime role without superuser or BYPASSRLS.
Test pooled connections, jobs, nested foreign keys and bulk paths. Membership lookup
uses the authenticated user identity before shop selection. Disallow self-granting roles.
Audit staff changes, exports, reversals, denied sensitive actions and device revocations
using identifiers and reason codes only.

## T2 · Login number format

For the Kenya pilot, accept a nine-digit national mobile number starting with 1 or 7,
prefixed by 0, 254 or +254. Accept single spaces or hyphens between digit groups,
ASCII digits only and at most 24 characters before normalization. This is the project's
initial input policy based on the [Communications Authority numbering plan](https://ca.go.ke/sites/default/files/2026-12/Telecommunication%20Numbering%20Plan%20for%20Kenya%20Dec%202026.pdf).
It checks shape only. It says nothing about assignment, reachability or ownership.
Store a single +254 form. Use that same key for future rate limits and OTP challenges.
Reject ambiguous input before calling a provider. Never expose a phone in object
display or an error message. The UUID is the stable identity across shops.

The [custom user](https://docs.djangoproject.com/en/6.1/topics/auth/customizing/)
is introduced in accounts.0001_initial before any app schema exists. New identities
default to an unusable password. Only the forthcoming verified OTP flow may provision
an account from public requests. No public registration endpoint is added here.

## T2 · Login challenge service

The initial policy uses six random decimal digits and a five-minute exclusive
deadline. A UUIDv4 request key identifies one challenge. Each check has its own
UUIDv4 attempt key. Retrying a send cannot deliver twice. Retrying an attempt
cannot test another guess or grant another login. Only a valid proof can create a
new account. Disabled users receive no login. The request path never reads users.

Limit sends to three per normalized phone and ten per peer IP over a rolling
15 minutes. Permit at most five failed code checks for a phone in the same
window, even across resends and changes of IP. Count up to twenty verification
submissions per peer including unknown challenges. Treat IPv4-mapped addresses
as IPv4. Use the direct connection address only. Trust no forwarded headers.

Django generates the code and hashes it with the configured password hasher.
Django's keyed digest separates phone and IP identifiers in throttle storage.
Keep the Django secret consistent across workers. Rotation invalidates outstanding
challenges and resets the keyed budgets. Acquire PostgreSQL locks in IP, phone,
challenge order. Invalidate older challenges on resend. Clear hashes on consumption,
exhaustion, observed expiry or reported delivery failure. The clock is server-side.

Deliver after commit through the in-memory SMS adapter. Never print codes or queue
them in Redis. A crash between commit and delivery requires a fresh request key.
No production SMS integration is authorized. T16 must set retention and deletion
rules for stale challenges and inactive budgets before use with real records.

These thresholds are initial project decisions. See the [NIST out-of-band guidance](https://pages.nist.gov/800-63-4/sp800-63b.html)
and [Django password functions](https://docs.djangoproject.com/en/6.1/topics/auth/passwords/).
SMS has known limitations and this does not establish an assurance level.

## T2 · Browser devices

A device record represents one login. It is account-wide and grants no shop access.
Each fresh browser login binds the new Django session to its own device UUID.
Both expire 24 hours after login. Cookies from before device binding require a
fresh login. These lifetime and migration choices apply to the browser only.

The middleware checks the current authenticated account, ownership, expiry and
revocation before any protected handler runs. Logout revokes the current device.
Revoking an owned device is idempotent and clears the caller's cookie immediately
when it revokes itself. Another browser's revoked session is cleared on its next
request. Requests already in progress may finish. List only the caller's active
devices with their UUID, creation time and whether they are the current browser.
Keep shop membership checks independent, and add the revocation audit event in T3.
T16 covers deletion of expired device records.

See [Django middleware](https://docs.djangoproject.com/en/6.1/topics/http/middleware/)
and [Django sessions](https://docs.djangoproject.com/en/6.1/topics/http/sessions/).

## T2 · Android token service

An Android login uses the same account-wide device record. The Android login
flow issues credentials only after successful OTP verification. Access
credentials expire after five minutes or at the device deadline, whichever is
earlier. The device expires 30 days after login. Rotation does not extend it.
These are initial server policy values.

Use separate opaque access and refresh values generated by Python's secrets
library. Persist only purpose-specific Django HMAC digests. Keep the existing
Django secret stable across workers. Secret rotation invalidates these
credentials. Bearer authentication checks the current generation, device and
account. Rotation locks the device in PostgreSQL, retires the old generation
and issues a new one in one transaction. Replaying a retired refresh revokes
that device and all its grants. Other devices remain independently revocable.

Keep retired digests through device expiry to detect replay. The Android client
must serialize refresh operations and sign in again after an ambiguous refresh
response. T16 will cover removal of expired records. The account API returns
credentials in the OTP exchange and refresh responses. Store them in platform
secure storage before wiring client authentication.

See [Python secrets](https://docs.python.org/3/library/secrets.html),
[Django row locks](https://docs.djangoproject.com/en/6.1/ref/models/querysets/#select-for-update),
and [RFC 9700 refresh rotation guidance](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.14.2).

## T2 · Android credential storage

Keep the validated access and refresh pair together under a single namespaced key
using [flutter_secure_storage 11.2.0](https://pub.dev/packages/flutter_secure_storage/versions/11.2.0).
The plugin uses Android Keystore key protection and AES-GCM storage by default.
The SDK and plugin minimum Android SDK are both 24. Backup stays disabled.
Use no fallback or automatic storage reset on errors. Expose generic failures only.
Reject storage calls from web and other platforms, including Android browsers.

One write avoids separate updates to the two tokens. It does not guarantee disk
durability after a crash. On ambiguous rotation or a storage error, block access
and require reauthentication before retrying any session operation. Do not erase
queued business records. The app lock must gate access independently. Mock channel
tests cannot establish on-device encryption or durability.

## T2 · Local PIN policy

Choose a separate six-digit ASCII PIN on Android after a successful OTP exchange
and before storing the session. Keep a salted verifier and five remaining attempts
in the same secure namespace, separate from the token pair. Never send a local
PIN to Django. Use [hashlib](https://pub.dev/packages/hashlib/versions/4.2.5)
Argon2id with the [OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
19 MiB, two-pass, one-lane profile, 16 random salt bytes and 32 output bytes.
Run the library functions off the UI isolate. Reject unexpected parameters and
bound verification cost. Keep the raw PIN out of persistence and diagnostics.

One foreground isolate controls local access. Start locked. Allow one attempt
at a time. Persist the reduced budget before checking a guess and reset on
success. Locking invalidates pending results. On exhaustion require a fresh
server login. Do not allow enrollment to replace an existing verifier or inherit
a session. Local logout invalidates attempts and removes tokens before the
verifier. Never clear pending business records as a side effect. Server logout
and revocation remain separate requirements.

The PIN is a local screen lock. It grants no server permissions. Its retry state
depends on the OS and plugin and cannot prevent a compromised device from
rolling back app data. Test forced termination and unlock latency on low-end
Android before relying on the control. The Android gate hides its child on every non-resumed lifecycle event.
Discard input and late results on interruption. Probe only for the token key on
startup and fail closed if the probe takes more than ten seconds. Keep the
public title screen separate from the locked home. Fresh OTP enrollment
mounts the gate and commits credentials after PIN confirmation.

## T2 · Android authentication transport

Bind one [HTTP client](https://pub.dev/packages/http/versions/1.7.0) to a trusted
HTTPS origin with no path, query, user info or fragment. Allow no redirects or
automatic retries. Bootstrap CSRF before every POST and require a Secure
host-only root cookie. Forward only that cookie value and the CSRF header.
Set the HTTPS origin explicitly. Limit each request to 15 seconds and each
reply body to 1024 bytes. Return status or generic failures only.

Reuse a LoginChallenge for a send retry. A deliberate resend creates a new one.
Each explicit proof submission gets its own UUIDv4. Never automatically replay
a proof after a lost verification response. No browser session or inbox access.

Block overlapping refreshes. An ambiguous or failed rotation disables further
rotation on the same client. Use one transport per login. The session controller
must serialize persistence and logout, discard uncertain state, and require
fresh authentication after failure. Do not create a second client to retry
an old grant. This transport has no default service origin or storage access.

## T2 · Android session ownership

Use one controller per login. OTP verification keeps the returned pair in
memory only until PIN enrollment succeeds. Locking invalidates a pending grant.
Never overwrite stored tokens when authenticating a second identity. A PIN
record without credentials cannot unlock. Replace that orphaned verifier only
after fresh OTP proof. Require a valid stored pair before opening on restart.

Serialize refresh, enrollment and verification. Before sending a refresh,
remove the local token pair. Save only the valid replacement. If the process
stops after deletion or the response is lost, prefer a new login over risking
a replay. The plugin's actual crash durability still needs device testing.
A lost connection during refresh can therefore require online reauthentication.
The PIN protects local access. The server remains authoritative for access,
permissions and revocation.

Logout locks immediately. Wait for pending writes before revoking the latest
pair, then clear session keys even if remote revocation cannot be confirmed.
Tell the user when only local logout succeeded. A storage deletion error must
be surfaced separately. This must never remove the future T10 outbox.

## T2 · Android sign-in screens

Only enable network login on Android when the trusted build supplies an
HTTPS origin via SHOP_API_ORIGIN. No default host, free-form host field,
SMS permission or inbox reader. The existing local shell remains available
without configuration. An invalid configured origin fails closed. Use
separate app identities and storage for separate environments. Never point
an installed application holding credentials at a different origin.

Retry a failed send with the same request ID for unchanged input. Explicitly
requesting another code starts a new challenge. Allow switching to a messaging
app to read a code, but clear input on pause even when no frame is drawn.
Ignore a late verification and drop uncommitted proof on interruption. After
interrupted PIN setup, check storage after any write finishes. Require a PIN
for a committed pair or fresh sign-in otherwise.

Keep sign-out available after local lockout. Distinguish a confirmed logout,
local-only removal and a failed erase. A failed erase blocks sign-in and
offers cleanup again. Revisit this flow before T10 introduces unsent data.
The shell has no protected business calls yet. Wire rotation to those calls
before relying on server access. Never infer server authorization from a PIN.

## T2 · Browser authentication transport

Use the page's HTTPS origin. Only the test constructor accepts a transport,
origin and cookie reader. Leave session cookies to browser fetch. Read the
current CSRF cookie after bootstrap on every POST, including after login
rotates CSRF. Reject missing, malformed or duplicate values. Never copy an
Android bearer to the browser or build a Cookie header in application code.

Accept only the documented empty success replies. Disable redirects, bound
the wait and serialize requests. Do not automatically replay a verification
after a timeout. Check the server's device list to recover browser session
state before offering a new login. The transport alone does not render UI.

References include the [Django CSRF guide](https://docs.djangoproject.com/en/6.1/howto/csrf/)
and [BrowserClient](https://pub.dev/documentation/http/latest/browser_client/BrowserClient-class.html).

## T2 · Browser device checks

GET /auth/devices is authoritative at startup and after an uncertain login.
Only 401 means signed out. Require one current device, unique UUIDv4 IDs and
the server's UTC timestamps. Reject impossible dates by round trip since
[Dart date parsing](https://api.dart.dev/dart-core/DateTime/parse.html)
normalizes overflowing fields. Bound the device response to 64 KiB as a
client memory precaution. Treat an oversized list or a network failure as
unavailable. Never grant access or retry the OTP based on such a response.

Only construct a revocation path from a validated device. Refresh the CSRF
cookie before the write. Recheck the list after revocation, including
self-revocation. The server checks ownership and remains authoritative even
if another tab has changed the session.

## T2 · Browser account screens

On HTTPS the web shell checks the current session before offering sign-in.
Recheck after proof, uncertain replies, session changes and a return to the
foreground with a previously active session. Clear digits on focus loss but
preserve the challenge while the user reads an SMS. Hide device details when
inactive. Keep account access closed on an unavailable check and offer retry.

Show the current browser first. Distinguish other sessions by sign-in time
to the second without revealing device UUIDs. The provisional display uses
Nairobi UTC+03:00 for recent sign-ins only. Centralize date and time display
in T4. Require inline confirmation before revoking another device. Read the
server's list after a write and warn on an unconfirmed change. Do not treat
a hidden panel or a failed network response as proof of logout.

## T3 · Read-only membership discovery

The authenticated server supplies the active account. Never take its UUID
or role from a client. A shop name is nonblank and at most 120 characters
as an initial input limit. Each account has at most one membership per
shop. Inactive memberships remain stored but grant no visibility.

Use my_shops for the account's list. It materializes results inside its own
transaction. For a selected shop, shop_scope verifies the active membership
then narrows access to that shop, including when an owner has several.
The caller must consume scoped results before leaving the context. Reject
nested contexts. Jobs must authenticate and establish fresh scope too.

The migration role owns both tables. The pre-existing shop_app role gets
SELECT only. [Forced row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
limits membership reads to the account's active rows. A shop must have a
visible matching membership. Missing identity sees nothing. An empty shop
setting is used only for identity discovery. Both identifiers use bound
parameters and [transaction-local settings](https://www.postgresql.org/docs/current/functions-admin.html).
This limits accidental ORM access. A database client able to run arbitrary
SQL can change these settings, so identity validation and the ban on
client-controlled SQL remain essential.

Run the isolated service checks after make check. The fixture script runs
only in the disposable shop_scope_test database. The runtime checks connect
as shop_app after migration and fixture setup. No tenant writes or HTTP
shop routes are enabled by this step.

## T3 · Authority within a selected shop

Require a server-selected action when entering shop_scope. Resolve the
stored role for that account and shop on each call. Never reuse a role from
another shop or accept one from a request. Deny unknown roles and actions.
Both roles can enter the shop and record sales or receive stock. Only owners
can see cost, profit and audit history, export or manage staff. No deletion
action exists. Adding an action requires an explicit decision for both roles.

These checks are prerequisites for later services. They grant no database
writes. Product fields, assigned deliveries, prices and receipt ownership
still require service-level checks before those operations become available.

## T3 · Denied actions in a shop

Record one event for each active attendant's denied owner-only action.
Use the selected shop, authenticated membership, server time, action and
reason code. The denial occurs before the service receives control.
Commit that event before raising the permission error. If the audit insert
fails, access still fails. An unrelated account has no membership in the
target shop and cannot put records in that shop's history.

The application can insert only its own scoped role denials. Only the
selected shop's active owners can read history. No update, delete or
truncate privilege is granted. This protects the trail from the runtime
role. Database administrators remain a separate trust boundary. Successful
staff changes, account-level device revocations and later business events
need their own event types and tests.

## T3 · Shop discovery with live credentials

The restricted database role needs access to the existing global login
records to resolve a browser session or Android bearer. The accounts
migration grants read and creation for that flow, column-specific updates
for login time, OTP limits, verification, rotation and revocation, and
session management including deletion. It grants no ability to change a
phone number or disable an identity. The isolated HTTP tests use this same
role and the in-memory SMS adapter. Shop grants remain separate.

## T3 · Creating a shop

For the first shop, an authenticated active account with no active
memberships can become an owner. An active owner may create additional
shops. An account with only active attendant roles cannot create one.
Past inactive roles never grant access to existing shops. No request can
supply the new owner, role or shop identifier.

Lock the account in an independent transaction before checking eligibility
and the UUIDv4 request key. Keep the original name per account and key.
Identical retries by a current owner return the original shop UUID. Reject
a changed name. Two accounts using the same key cannot share a result.

The application inserts a creation request through the ORM. Forced row
policies restrict discovery and insertion to that account. The after-insert
trigger must insert a fresh shop before its owner and audit event. A
collision aborts the transaction. The application cannot directly insert
shops or memberships. The trigger runs as the migration role with qualified
tables, a fixed search path and public execution revoked. Use the separate
non-superuser migration role. See PostgreSQL guidance on
[function privileges](https://www.postgresql.org/docs/current/sql-createfunction.html)
and [row policies](https://www.postgresql.org/docs/current/sql-createpolicy.html).

## T3 · Owner-only membership reads

Keep membership discovery limited to the current account. Resolve the
owner's active membership before setting a transaction-local staff flag.
The flag alone confers no authority. A PostgreSQL policy also checks the
selected shop and calls a fixed, no-argument function returning only
whether the account owns that shop. This avoids recursion through the
membership read policy. The function runs under the separate migration
role with a fixed search path, a policy limited to the current owner's
row and no public execution. It grants no membership writes. Recheck the
account's selected-shop role on every page, including for users who own
one shop and attend another.

## T3 · Changing attendant access

Require an active owner and a known account UUID. This avoids a searchable
phone directory. Never accept a caller-selected role, owner transfer or
self-change. A grant requires an active account. Revocation keeps the
membership and its audit links. Every later access checks active membership.
Keep an inactive account revocable. Invitations and phone lookup are outside
this operation.

Serialize changes by locking actor and target accounts in UUID order.
Bind the request ID to the acting membership, target and desired state.
Replaying an old grant after removal returns its original result without
restoring access. A new request for the current state conflicts.

The runtime can submit an immutable request within owner staff scope.
A restricted trigger validates the matching shop, account and membership
when changing an attendant, never an owner. It writes the actor and subject
membership IDs to history in the same transaction. The runtime cannot edit
membership rows directly. The separate migration role, fixed search path
and trigger privilege rules used for shop creation also apply here.

## T3 · Account-wide revocation audit

A device is global to a login, so no shop owns its revocation. A database
trigger records one DeviceRevocation on the first transition to revoked.
The row contains only the device UUID, account UUID, revocation timestamp
and a fixed reason code. Retrying a revoke never creates another event.
Reactivation or rewriting the timestamp is forbidden. The event rolls
back if revocation rolls back. No historical actor or cause is inferred
for devices revoked before this migration.

The runtime role cannot query the log, call its trigger directly or
edit the history. Shop owners cannot see it in the shop audit endpoint.
Keep these identifiers in the T16 retention and deletion review.
