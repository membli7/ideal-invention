from uuid import UUID

from django.db import connection


def lock_stock(shop_id: UUID) -> None:
    # All stock writers take this transaction-scoped lock before reading
    # balances. A key collision only serializes two otherwise independent shops.
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(%s::bigint)", [shop_id.int % (2**63)]
        )
