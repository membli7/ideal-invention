# 001 · Architecture

Use one Flutter client, Android first, with English and Swahili resources. Keep web and
API same-origin. A Django REST Framework modular monolith owns business rules. This keeps
sale, inventory, debt, journal and audit updates inside one database transaction.
PostgreSQL is authoritative. Celery and Redis handle retryable jobs after commit.
A failed queue must never undo a completed sale. Persist work intent before dispatch.
Workers receive opaque IDs, reload membership and use the same scoped services.

Use Docker Compose for development and a read-only GitHub Actions token for checks.
Separate migration and application roles. No production endpoints or credentials in CI.
Default to KES, Nairobi business dates and UTC timestamps. Keep device event time,
server receipt time and application order separate. Exclude iOS, payroll, cards and tax filing.

## T4 · Authenticated navigation

Use the device language until the user selects English or Swahili.
The selection lives in memory for the running app. Keep the current
sign-in or PIN step mounted during a language change.

The browser opens on device controls. Android opens on the PIN-protected
home screen when an API origin is configured. Both let the user open
their shop list. Keep navigation inside the authenticated widget tree
so a backgrounded session cannot leave a separate route showing names.

Fetch one page on demand. Discard the visible page before a new request.
Connection failures and deadlines show the connection message. Other
errors and an empty successful reply have separate messages. Retry reads
only on a user action. Never cache names or credentials in navigation
state across sessions. A rejected session requires reauthentication.
Directory access here is read-only. Offline business recording belongs to T10.
