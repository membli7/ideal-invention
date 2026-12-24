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
