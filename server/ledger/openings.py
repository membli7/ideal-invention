"""Read only the latest opening or cancellation for each liquid account."""

from uuid import UUID

from accounts.models import User
from shops.permissions import Action
from shops.scope import shop_scope

from .models import LedgerEntry
from .posting import OPENING_KINDS


def current_openings(user: User, shop_id: UUID) -> dict[str, object]:
    with shop_scope(user, shop_id, Action.MANAGE_LEDGER):
        rows = (
            LedgerEntry.objects.filter(
                shop_id=shop_id,
                position=1,
                account__kind__in=OPENING_KINDS,
                journal__event__in=("opening", "reversal"),
                journal__successor__isnull=True,
            )
            .select_related("account", "journal")
            .order_by("account__kind")
        )
        return {
            "openings": [
                {
                    "id": str(row.journal_id),
                    "kind": row.account.kind,
                    "reversed": row.journal.event == "reversal",
                    "cents": (
                        None
                        if row.journal.event == "reversal"
                        else str(row.debit_cents - row.credit_cents)
                    ),
                }
                for row in rows
            ]
        }
