# T0 threat model

Scope covers Android, the browser, the API, workers and offline storage. These are design
requirements. The test column names future evidence, not tests already passed.

## Assets and boundaries

Protect customer and staff identity, balances, debt histories, receipts, SMS contents,
stock and cost records, audit history, unsent operations, session credentials, signing
keys and backups. A device, a third-party message and a background task can all supply
incorrect data. Only the server can commit financial effects.

1. An owner or attendant unlocks a device. Authentication crosses TLS into the API and
   the SMS adapter. Only the minimum delivery data goes to an authorized provider.
2. Android saves a pending event and outbox entry together. On reconnection the API checks
   the session, current membership, resource and operation before accessing shop data.
3. Services lock affected rows, compute amounts, post balanced entries, stock changes,
   audit metadata and the sync result in one PostgreSQL transaction. Redis carries job
   identifiers only. Workers recheck scope before reading private data.
4. Files go to private quarantine. Validated input becomes a preview. An explicit confirmation
   is a separate command. OCR stays local or fake until consent and provider authorization.
5. Reports return to authorized clients. A shopkeeper previews customer text and chooses
   the recipient in the share sheet. Once sent the app cannot recall it.
6. Backups leave the database boundary encrypted. Keep keys separate and restore only in
   an isolated environment. Treat logs and monitoring as separate disclosure boundaries.
7. A shopkeeper starts a [barcode scan](decisions/catalog.md).
   Process frames in memory on the device. Only the reviewed digits enter
   a search or product draft. Apply the normal server-side authorization
   and validation at submission, regardless of how a code was entered.

## Public endpoint allowlist

Anonymous access is limited to GET /health (constant liveness), GET /auth/csrf
(CSRF cookie only), POST /auth/otp/request, POST /auth/otp/verify and
POST /auth/android/verify. Both verification routes consume the same single-use proof. The server
does not serve the Flutter page. A separate non-cacheable GET supplies Django's
CSRF cookie before the first POST without creating a session or disclosing identity.
No cross-origin grant is sent. Require HTTPS, a valid CSRF token and Django's
origin or referer checks on every browser write, including POST /auth/logout.
Accept only the current session for logout. Require an active session and ownership
for device listing and revocation. Validate device ownership, expiry and revocation
before accepting a browser session. Apply the phone and IP limits in
[the login policy](decisions/auth.md) before issuing or verifying codes. No anonymous refresh, uploads, reports, admin or callback in v1.
Android refresh requires a refresh bearer and logout requires an access bearer.
Each Android authentication POST also requires the CSRF cookie and header. Keep
bearers out of URLs and logs. Apply a separate direct-peer refresh budget. Static client assets contain no shop data.
Before Phase 7, document and test the callback exception separately.

## Control and test register

| ID | Actor and harm | Prevent or contain | Required evidence |
|---|---|---|---|
| R01 | Outsider takes over a phone account | Generic replies, phone and IP limits, hashed single-use expiring challenges | T2 compare responses, expire, exhaust attempts and race two verifications |
| R02 | Another shop reads or edits records | Check membership plus object shop, scope joins and workers, enforce RLS | T3 run every route under both shops, test foreign references and reused connections |
| R03 | Dishonest attendant changes prices or reads profit | Server totals, narrow input and output fields, immutable audit trail | T3 matrix denies role escalation and exports, T8 reject altered prices, T14 inspect report access |
| R04 | Stolen phone reveals records or submits queued sales | Encrypted store, PIN, secure tokens, remote revocation and lock pending records | T2 revoke both token types, T10 reconnect revoked device and verify no posting or silent wipe |
| R05 | Forged M-Pesa message inflates receipts | Unverified source, preview, unique shop code, explicit matching without new revenue | T11 test altered text, duplicate code, reversal and cross-shop reuse |
| R06 | Forged or replayed callback credits wrong shop | Disable v1 route, later bind merchant and amount, require status confirmation | T3 reject absent route, Phase 7 test wrong merchant, replay, delay and failed confirmation in sandbox |
| R07 | Malicious upload exhausts resources or injects instructions | Limit bytes, pixels and rows, inspect type, re-encode images, isolate parsing, drafts only | T5 reject oversized CSV and invalid JPEG, test private photo access and signed expiry, T15 exercise disguised files, hostile OCR and timeouts |
| R08 | Repeated delivery doubles money or stock | Unique operation ID, payload binding and atomic posting | T8 duplicate submit, T10 interrupt before commit and after commit before acknowledgement |
| R09 | Concurrent sales corrupt stock or margins | Lock product rows consistently, preserve unknown cost and negative stock flags | T6 concurrent receipts, T8 cost snapshot, T10 two devices sell last unit |
| R10 | Browser attacker submits writes or steals session | Same-origin cookies, CSRF, restrictive headers and no token logs | T1-AUDIT inspect headers and CORS, T2 reject missing or foreign CSRF context |
| R11 | Insider exports personal data or formulas | Owner-only export, neutralize formula cells, redact logs and minimize share text | T5 formula fixtures, T13 share preview, T14 export permissions, T16 deletion review |
| R12 | Operator loses records or exposes backups | Separate keys, limit backup access, restore drills and sanitized telemetry | T18 restore and reconcile counts, balances and permissions in isolation |
| R13 | Compromised build leaks secrets | Read-only CI, pinned actions, dependency review and secret scanning | T1 detect disposable fake secret, T1-AUDIT inspect permissions, T17 inspect release bundles |
| R14 | Staff hides changes by editing history | Deny edits to posted entries and audit events, use linked reversals | T3 deny audit updates, T6 reverse movements, T7 check balanced reversals and duplicate reversal handling |
| R15 | A camera plugin captures private surroundings or requests extra permissions | Video only during a scan, stop on inactivity or timeout, never save frames, offer manual input | T5 test late frames, cancellation and camera denial, inspect merged APK permissions, T17 recheck release APK |

Residual risk includes stale offline rights until reconnection, permanent loss of a destroyed
unsynced device and misdirected shares. Show sync status, last successful sync and recipient
preview. A pasted message alone never proves settlement.

Design references: [OWASP authorization](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html),
[OWASP uploads](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html)
and [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html).

## Evidence and priority

At 0c7af6c the only executable path is Makefile line 2 invoking tools/check_docs.py
on repository text. This local check has the caller's privileges. It proves no runtime
security property. Run reviewed revisions without deployment credentials. AGENTS.md
(Security rules) and task.md (T0 through T19) define the intended boundaries above.
Start with account takeover and cross-shop isolation because either could affect every
record in a shop. Next verify posting integrity, offline recovery and sensitive uploads.
R06 depends on adding a callback after pilot. No attack or production exposure is asserted.

## T3 evidence · 2026-12-27

The [permission matrix](../server/tests/test_permission_matrix.py) covers
13 route patterns and 15 method combinations. It checks paths, handlers,
methods, anonymous responses and CSRF. The five public exceptions remain
unchanged. Account and device access follows account identity across shops.
The [shop API](api.md) adds no anonymous access.

| Threat | Evidence and remaining boundary |
|---|---|
| **R02** | The [runtime suite](../server/shops/runtime_checks.py) checks all six shop and audit tables for active forced row security and tests that the runtime login cannot assume an owner or bypass role. Tests include missing scope, rollback, reused connections and foreign memberships. Repeat these checks on future business tables and jobs. |
| **R03** | [Role tests](../server/tests/test_shop_permissions.py) and HTTP tests cover both roles, including an account with different roles in two shops. Staff actions reject self-changes and injected roles. Future sales, receiving and reporting endpoints need their own field and permission tests. |
| **R14** | The runtime login cannot edit or delete history. Shop creation and staff changes commit with their events. Denials use fixed codes and identifiers. Shop owners cannot read global device revocation history. Database administrators remain a separate trust boundary. |

The server sets transaction-local identifiers after authentication.
A database session allowed to execute arbitrary SQL could change that
context. Restrict database credentials and use parameterized queries.
Verify grants and trigger ownership in each environment. CI tests use
disposable roles. Gate 1 still requires the T2–T4 review.
