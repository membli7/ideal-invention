"""Owner-only immutable history, newest events first."""

from uuid import UUID

from django.core import signing
from django.db.models import Q

from accounts.models import User
from shops.permissions import Action
from shops.scope import shop_scope

from .models import AuditEvent

PAGE_SIZE = 50


def history(user: User, shop_id: UUID, cursor: str | None) -> dict[str, object]:
    with shop_scope(user, shop_id, Action.VIEW_AUDIT):
        events = AuditEvent.objects.filter(shop_id=shop_id)
        signer = signing.Signer(salt=f"audit.history.{user.pk}.{shop_id}")
        if cursor is not None:
            if not 1 <= len(cursor) <= 512 or not cursor.isascii():
                raise ValueError
            try:
                last = events.get(pk=UUID(signer.unsign(cursor)))
            except (signing.BadSignature, AuditEvent.DoesNotExist):
                raise ValueError from None
            events = events.filter(
                Q(occurred_at__lt=last.occurred_at)
                | Q(occurred_at=last.occurred_at, pk__lt=last.pk)
            )
        rows = list(events.order_by("-occurred_at", "-pk")[: PAGE_SIZE + 1])
        return {
            "events": [
                {
                    "id": str(row.pk),
                    "membership_id": str(row.membership_id),
                    **(
                        {"subject_id": str(row.subject_id)}
                        if row.subject_id is not None
                        else {}
                    ),
                    "action": row.action,
                    "reason": row.reason,
                    "occurred_at": row.occurred_at.isoformat().replace("+00:00", "Z"),
                }
                for row in rows[:PAGE_SIZE]
            ],
            "next": signer.sign(str(rows[PAGE_SIZE - 1].pk))
            if len(rows) > PAGE_SIZE
            else None,
        }
