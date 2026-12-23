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
