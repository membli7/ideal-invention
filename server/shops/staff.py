"""List memberships in a selected shop for its active owner."""

from uuid import UUID

from django.core import signing

from accounts.models import User

from .models import Membership
from .permissions import Action
from .scope import shop_scope

PAGE_SIZE = 50


def list_staff(user: User, shop_id: UUID, cursor: str | None) -> dict[str, object]:
    with shop_scope(user, shop_id, Action.MANAGE_STAFF):
        members = Membership.objects.filter(shop_id=shop_id)
        signer = signing.Signer(salt=f"staff.list.{user.pk}.{shop_id}")
        if cursor is not None:
            if not 1 <= len(cursor) <= 512 or not cursor.isascii():
                raise ValueError
            try:
                after = UUID(signer.unsign(cursor))
            except signing.BadSignature:
                raise ValueError from None
            members = members.filter(pk__gt=after)
        rows = list(members.order_by("pk")[: PAGE_SIZE + 1])
        return {
            "memberships": [
                {
                    "id": str(row.pk),
                    "user_id": str(row.user_id),
                    "role": row.role,
                    "active": row.is_active,
                }
                for row in rows[:PAGE_SIZE]
            ],
            "next": signer.sign(str(rows[PAGE_SIZE - 1].pk))
            if len(rows) > PAGE_SIZE
            else None,
        }
