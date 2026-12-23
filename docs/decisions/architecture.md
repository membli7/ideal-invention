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
