"""Only server-authenticated principals may enter these shop contexts."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from django.db import connection, transaction

from accounts.models import User
from audit.models import AuditEvent

from .models import Membership, Shop
from .permissions import Action, allows


class ShopNotVisible(PermissionError):
    pass


@contextmanager
def _identity(user: User) -> Iterator[None]:
    if not isinstance(user, User) or not user.is_active or user.pk is None:
        raise PermissionError
    if connection.in_atomic_block or not connection.get_autocommit():
        raise RuntimeError("Shop access requires its own transaction")
    with transaction.atomic(durable=True):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('shop.user_id', %s, true), "
                "set_config('shop.shop_id', '', true), set_config('shop.staff', 'off', true)",
                [str(user.pk)],
            )
        yield


def my_shops(user: User, *, after: UUID | None = None, limit: int = 50) -> list[Shop]:
    with _identity(user):
        query = Shop.objects.filter(membership__user=user, membership__is_active=True)
        if after is not None:
            query = query.filter(pk__gt=after)
        return list(query.order_by("id")[:limit])


@contextmanager
def shop_scope(user: User, shop_id: UUID, action: Action) -> Iterator[Membership]:
    with _identity(user):
        try:
            membership = Membership.objects.get(
                user=user, shop_id=shop_id, is_active=True
            )
        except Membership.DoesNotExist:
            raise ShopNotVisible from None
        if not isinstance(action, Action):
            raise PermissionError
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('shop.shop_id', %s, true)", [str(shop_id)]
            )
        if allows(membership.role, action):
            if action is Action.MANAGE_STAFF:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT set_config('shop.staff', 'on', true)")
            yield membership
            return
        # No caller code has run. Commit the denial before raising, so the
        # history survives without committing a failed business operation.
        AuditEvent.objects.create(
            shop_id=shop_id,
            membership=membership,
            action=action.name,
            reason="ROLE_DENIED",
        )
    raise PermissionError
